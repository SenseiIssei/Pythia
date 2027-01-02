//! The user's own scripts in a terminal: `chartaurus script` and `chartaurus
//! roles --script`. `scripts.js` is what the app runs too (src/script), packed by
//! `npm run scripts:terminal`, in a small engine that has no network, no files
//! and no clock to wait on. A script is read by that code, never run as
//! JavaScript. Like the roles this has no HTTP route.

use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

use pythia_core::roles_candles::{file, pair, Bar, Binance};
use rquickjs::{CatchResultExt, Context, Ctx, Exception, Function, Object, Promise, Runtime};
use serde::{Deserialize, Serialize};
use serde_json::Value;

const CODE: &str = include_str!("scripts.js");
const MEMORY: usize = 512 << 20;
const STACK: usize = 4 << 20;
/// Of calculating; waiting for candles does not count.
const PATIENCE: Duration = Duration::from_secs(120);
/// As many as one chart of the app keeps.
pub(crate) const MOST_BARS: u32 = 6_000;
const LENGTHS: [(&str, i64); 8] =
    [("1m", 60_000), ("3m", 180_000), ("5m", 300_000), ("15m", 900_000), ("30m", 1_800_000), ("1h", 3_600_000), ("4h", 14_400_000), ("1d", 86_400_000)];

/// What `src/script/terminal.ts` is asked.
#[derive(Debug, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct Job {
    pub name: String,
    pub text: String,
    pub set: Vec<(String, String)>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub market: Option<String>,
    pub tf: String,
    pub bars: Vec<Bar>,
    pub file: bool,
    pub test: bool,
    /// Also say what a strategy brought on all the candles together.
    pub record: bool,
    pub cost_bps: f64,
    pub shorts: bool,
}

#[derive(Debug, Deserialize)]
pub(crate) struct Input {
    label: String,
    value: Value,
    #[serde(default)]
    options: Option<Vec<Value>>,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct Report {
    title: String,
    strategy: bool,
    inputs: Vec<Input>,
    notes: Vec<String>,
    pub says: String,
    first: Option<Part>,
    later: Option<Part>,
    too_short: bool,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct Part {
    from: f64,
    to: f64,
    net: f64,
    hold: f64,
    max_fall: f64,
    trades: u32,
    wins: u32,
    random: Option<Random>,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct Random {
    median: f64,
    as_good: f64,
}

/// The answer as it came, for `--json`, and read.
pub(crate) async fn ask(job: Job) -> Result<(Value, Report), String> {
    let here = tokio::runtime::Handle::current();
    let text = tokio::task::spawn_blocking(move || {
        let binance = Binance::default();
        calculate(&job, move |symbol, tf, count| here.block_on(binance.candles(symbol, tf, count)))
    })
    .await
    .map_err(|e| format!("the script stopped: {e}"))??;
    let mut v: Value = serde_json::from_str(&text).map_err(|e| format!("the script's answer cannot be read: {e}"))?;
    if let Some(e) = v["error"].as_str() {
        return Err(e.to_string());
    }
    let report = Report::deserialize(&v["ok"]).map_err(|e| format!("the script's answer cannot be read: {e}"))?;
    Ok((v["ok"].take(), report))
}

fn calculate(job: &Job, candles: impl Fn(&str, &str, u32) -> Result<Vec<Bar>, String> + 'static) -> Result<String, String> {
    let odd = |e: rquickjs::Error| format!("the script engine does not start: {e}");
    let runtime = Runtime::new().map_err(odd)?;
    runtime.set_memory_limit(MEMORY);
    runtime.set_max_stack_size(STACK);
    let waited = Arc::new(AtomicU64::new(0));
    let (began, lent) = (Instant::now(), waited.clone());
    runtime.set_interrupt_handler(Some(Box::new(move || began.elapsed() > PATIENCE + Duration::from_millis(lent.load(Ordering::Relaxed)))));
    let context = Context::full(&runtime).map_err(odd)?;
    let job = serde_json::to_string(job).map_err(|e| e.to_string())?;
    context.with(|cx| {
        let read = Function::new(cx.clone(), move |cx: Ctx<'_>, symbol: String, tf: String, count: f64| -> rquickjs::Result<String> {
            let asked = Instant::now();
            let got = candles(&symbol, &tf, count.clamp(1.0, 10_000.0) as u32);
            waited.fetch_add(asked.elapsed().as_millis() as u64, Ordering::Relaxed);
            got.and_then(|b| serde_json::to_string(&b).map_err(|e| e.to_string())).map_err(|e| Exception::throw_message(&cx, &e))
        });
        let run = || -> rquickjs::Result<String> {
            // The engine has no timers, and nothing in here has to wait.
            cx.eval::<(), _>("globalThis.performance ??= { now: () => Date.now() }; globalThis.setTimeout = (f) => void Promise.resolve().then(() => f());")?;
            cx.eval::<(), _>(CODE)?;
            let answer: Function = cx.globals().get::<_, Object>("chartaurus")?.get("answer")?;
            answer.call::<_, Promise>((job, read?))?.finish()
        };
        run().catch(&cx).map_err(|e| {
            if began.elapsed() > PATIENCE {
                format!("the script was stopped after {} seconds", PATIENCE.as_secs())
            } else {
                format!("the script stopped: {}", e.to_string().lines().next().unwrap_or_default())
            }
        })
    })
}

pub(crate) fn read(p: &PathBuf) -> Result<String, String> {
    std::fs::read_to_string(p).map_err(|e| format!("{} cannot be read: {e}", p.display()))
}

/// `Length=20` as typed.
pub(crate) fn settings(typed: &[String]) -> Result<Vec<(String, String)>, String> {
    typed
        .iter()
        .map(|s| s.split_once('=').map(|(k, v)| (k.trim().to_string(), v.trim().to_string())).ok_or_else(|| format!("write a setting as \"Name=value\", not `{s}`")))
        .collect()
}

pub(crate) fn name_of(p: &std::path::Path) -> String {
    p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default()
}

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Request {
    script: PathBuf,
    market: String,
    tf: String,
    bars: u32,
    set: Vec<String>,
    candles: Option<PathBuf>,
    /// Percent of one side of a trade.
    cost: f64,
    shorts: bool,
    newest: bool,
    watch: bool,
    json: bool,
}

pub(crate) async fn run(request: &str) -> Result<(), String> {
    let r: Request = serde_json::from_str(request).map_err(|e| format!("this request cannot be read: {e}"))?;
    if !(0.0..=10.0).contains(&r.cost) {
        return Err("--cost is the percent one side of a trade costs, from 0 to 10".into());
    }
    let text = read(&r.script)?;
    let bars = r.candles.as_ref().map(|p| file(&read(p)?)).transpose()?;
    let tf = match &bars {
        Some(b) if r.tf.is_empty() => length_of(b)?,
        _ if r.tf.is_empty() => "1d",
        _ => LENGTHS.iter().find(|(n, _)| *n == r.tf).map(|(n, _)| *n).ok_or_else(|| format!("there are no candles of {}. There are {}", r.tf, LENGTHS.map(|l| l.0).join(", ")))?,
    };
    let job = || -> Result<Job, String> {
        Ok(Job { name: name_of(&r.script), text: text.clone(), set: settings(&r.set)?, tf: tf.into(), file: bars.is_some(), cost_bps: r.cost * 100.0, shorts: r.shorts, ..Job::default() })
    };
    if r.market.trim().is_empty() && bars.is_none() {
        let (v, report) = ask(job()?).await?;
        if r.json {
            println!("{}", serde_json::to_string_pretty(&v).unwrap_or_default());
        } else {
            print!("{}", about(&report));
        }
        return Ok(());
    }
    if r.watch && bars.is_some() {
        return Err("a file does not change. --watch needs a market of Binance".into());
    }
    let market = match &bars {
        Some(_) if r.market.trim().is_empty() => name_of(r.candles.as_deref().unwrap_or(&r.script)),
        Some(_) => r.market.trim().to_string(),
        None => pair(&r.market).map(|(coin, money)| format!("{coin}{money}"))?,
    };
    let binance = Binance::default();
    let count = r.bars.clamp(50, MOST_BARS);
    let full = |bars: Vec<Bar>, test: bool| -> Result<Job, String> {
        if bars.is_empty() {
            return Err("there are no candles".into());
        }
        Ok(Job { market: Some(market.clone()), bars, test, ..job()? })
    };
    let first = match bars.clone() {
        Some(mut b) => {
            b.drain(..b.len().saturating_sub(MOST_BARS as usize));
            b
        }
        None => binance.candles(&market, tf, count).await?,
    };
    let (mut v, report) = ask(full(first, !r.watch)?).await?;
    if r.json {
        if !r.newest {
            v["later"] = Value::Null;
        }
        println!("{}", if r.watch { v.to_string() } else { serde_json::to_string_pretty(&v).unwrap_or_default() });
    } else {
        for n in &report.notes {
            eprintln!("note: {n}");
        }
        println!("{}", report.says);
        if !r.watch {
            print!("{}", tested(&report, &r));
        }
    }
    let step = LENGTHS.iter().find(|(n, _)| *n == tf).map_or(86_400_000, |(_, ms)| *ms);
    while r.watch {
        // An exchange needs a moment to close a candle.
        let now = super::now_ms();
        tokio::time::sleep(Duration::from_millis((step - now.rem_euclid(step) + 2_000) as u64)).await;
        let next = match binance.candles(&market, tf, count).await.and_then(|b| full(b, false)) {
            Ok(j) => ask(j).await,
            Err(e) => Err(e),
        };
        match next {
            Ok((v, _)) if r.json => println!("{v}"),
            Ok((_, report)) => println!("\n{}", report.says),
            // A line that is down is back at the next candle.
            Err(e) => eprintln!("chartaurus: {e}"),
        }
    }
    Ok(())
}

/// The usual distance between two candles of a file.
fn length_of(bars: &[Bar]) -> Result<&'static str, String> {
    let mut apart: Vec<i64> = bars.windows(2).map(|w| (w[1][0] - w[0][0]) as i64).collect();
    apart.sort_unstable();
    let usual = *apart.get(apart.len() / 2).ok_or("the file has too few candles")?;
    LENGTHS.iter().find(|(_, ms)| *ms == usual).map(|(n, _)| *n).ok_or_else(|| format!("the candles of the file are {} minutes long. Possible are {}", usual / 60_000, LENGTHS.map(|l| l.0).join(", ")))
}

fn about(r: &Report) -> String {
    let mut out = format!("{} is fine, a {}.\n", if r.title.is_empty() { "The script" } else { &r.title }, if r.strategy { "strategy" } else { "indicator" });
    for n in &r.notes {
        out += &format!("note: {n}\n");
    }
    if !r.inputs.is_empty() {
        out += "\nSettings, change one with --set \"Name=value\"\n";
    }
    for i in &r.inputs {
        let show = |v: &Value| v.as_str().map(String::from).unwrap_or_else(|| v.to_string());
        let pick = i.options.as_ref().map(|o| format!("   one of {}", o.iter().map(show).collect::<Vec<_>>().join(", "))).unwrap_or_default();
        out += &format!("  {} = {}{pick}\n", i.label, show(&i.value));
    }
    out + "\nName a market to run it, for example BTCUSDT.\n"
}

fn tested(report: &Report, r: &Request) -> String {
    if report.too_short {
        return "\nToo few candles for a test. Take shorter candles or another market.\n".into();
    }
    let (Some(first), Some(later)) = (&report.first, &report.later) else { return String::new() };
    let mut out = format!("\nTested with {}% costs for each side of a trade{}\n", r.cost, if r.shorts { ", also betting on falling prices" } else { "" });
    out += &line("The older 70%", first);
    if r.newest {
        out += &line("The newest 30%", later);
    } else {
        out += "  The newest 30% are kept apart. Look at them once you are done changing things, with --newest\n";
    }
    out + "The past says nothing certain about the future, and this is no advice.\n"
}

fn line(what: &str, p: &Part) -> String {
    let day = |ms: f64| chrono::DateTime::from_timestamp_millis(ms as i64).map(|t| t.format("%Y-%m-%d").to_string()).unwrap_or_default();
    let pct = |x: f64| format!("{:+.1}%", x * 100.0);
    let mut out = format!(
        "  {what}, {} to {}: {} after costs, simply holding {}. {} trades, {} with a gain, deepest fall {:.1}%\n",
        day(p.from),
        day(p.to),
        pct(p.net),
        pct(p.hold),
        p.trades,
        p.wins,
        p.max_fall.abs() * 100.0
    );
    if let Some(x) = &p.random {
        out += &format!("    The same trades at random moments: {} in the middle, and {:.0}% of them did as well or better\n", pct(x.median), x.as_good * 100.0);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const DAY: i64 = 86_400_000;
    const TREND: &str = "//@version=5\nstrategy(\"Trend\")\nn = input.int(20, \"Length\")\na = ta.sma(close, n)\nplot(a, \"Average\")\nif ta.crossover(close, a)\n    strategy.entry(\"L\", strategy.long)\nif ta.crossunder(close, a)\n    strategy.close(\"L\")\n";

    fn bars(n: i64) -> Vec<Bar> {
        (0..n)
            .map(|i| {
                let c = 100.0 + (i as f64 / 9.0).sin() * 12.0;
                [(1_600_000_000_000 / DAY * DAY + i * DAY) as f64, c, c + 1.0, c - 1.0, c, 5.0]
            })
            .collect()
    }
    fn job(text: &str, n: i64) -> Job {
        Job { name: "Mine".into(), text: text.into(), market: Some("BTCUSDT".into()), tf: "1d".into(), bars: bars(n), test: true, cost_bps: 15.0, ..Job::default() }
    }
    fn answer(j: &Job) -> Value {
        serde_json::from_str(&calculate(j, |s, tf, n| if s == "ETHUSDT" { assert_eq!(tf, "1d"); Ok(bars(i64::from(n).min(700))) } else { Err(format!("Binance has no market {s}")) }).unwrap()).unwrap()
    }

    #[test]
    fn a_strategy_is_tested_with_its_settings() {
        let v = answer(&Job { set: vec![("length".into(), "10".into())], ..job(TREND, 700) });
        let r = Report::deserialize(&v["ok"]).unwrap();
        assert!(r.says.contains("on 700 candles of 1d") && r.says.contains("It is a strategy") && !r.says.contains("finished trade"), "{}", r.says);
        assert_eq!(r.inputs[0].value, 10);
        let (a, b) = (r.first.as_ref().unwrap(), r.later.as_ref().unwrap());
        assert!(a.trades > 5 && b.trades > 1 && a.to <= b.from + DAY as f64, "{a:?} {b:?}");
        let out = tested(&r, &Request { cost: 0.15, ..Request::default() });
        assert!(out.contains("The older 70%") && out.contains("kept apart") && !out.contains("The newest 30%, "), "{out}");
        assert!(tested(&r, &Request { newest: true, ..Request::default() }).contains("The newest 30%, "));
    }

    #[test]
    fn other_markets_are_read_and_what_is_missing_is_said() {
        let other = |s: &str| format!("//@version=5\nindicator(\"X\")\nplot(request.security(\"{s}\", \"D\", close), \"Other\")\n");
        let v = answer(&job(&other("ETHUSDT"), 600));
        assert!(v["ok"]["says"].as_str().unwrap().contains("\"Other\": now"), "{v}");
        assert!(answer(&job(&other("NOPEUSDT"), 600))["error"].as_str().unwrap().contains("no market NOPEUSDT"));
        assert!(answer(&job(&other("NASDAQ:AAPL"), 600))["error"].as_str().unwrap().starts_with("line 3: In a terminal"));
        let v = answer(&Job { file: true, ..job(&other("ETHUSDT"), 600) });
        assert!(v["error"].as_str().unwrap().contains("other candles than the file has"), "{v}");
    }

    #[test]
    fn mistakes_name_their_line_and_a_script_is_no_program() {
        assert!(answer(&job("//@version=5\nindicator(\"X\")\nplot(ta.nope(close))", 100))["error"].as_str().unwrap().starts_with("line 3:"));
        let v = answer(&Job { set: vec![("Size".into(), "1".into())], ..job(TREND, 100) });
        assert!(v["error"].as_str().unwrap().contains("It has: Length"), "{v}");
        assert!(answer(&Job { set: vec![("Length".into(), "1.5".into())], ..job(TREND, 100) })["error"].as_str().unwrap().contains("whole number"));
        assert!(answer(&job("globalThis.chartaurus = 1", 100))["error"].is_string());
        assert!(answer(&job(TREND, 100))["ok"]["tooShort"].as_bool().unwrap());
        let read = answer(&Job { market: None, ..job(TREND, 0) });
        let read = about(&Report::deserialize(&read["ok"]).unwrap());
        assert!(read.contains("Trend is fine, a strategy.") && read.contains("Length = 20"), "{read}");
    }

    #[test]
    fn a_file_says_how_long_its_candles_are() {
        assert_eq!(length_of(&bars(9)).unwrap(), "1d");
        assert!(length_of(&[[0.0; 6], [7_200_000.0, 1.0, 1.0, 1.0, 1.0, 1.0]]).unwrap_err().contains("120 minutes"));
        assert!(length_of(&bars(1)).is_err());
        assert!(settings(&["Length".into()]).is_err());
    }
}
