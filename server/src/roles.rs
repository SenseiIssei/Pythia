//! `pythia-server roles <json>`: the four roles (docs/AI.md) without the desktop
//! app and without a running backend. `chartaurus roles` starts it. It reads
//! candles, asks the model named in the environment, prints the answer and ends.
//! There is no HTTP route to it: this port has no login, and a question costs.

use std::path::PathBuf;

use pythia_core::ai_budget::{self, Budget};
use pythia_core::llm::{self, LlmConfig, Provider};
use pythia_core::roles::{price, Ask, Entry, Roles, Setup, Verdict, View};
use pythia_core::roles_candles::{close_at, file, pair, Binance};
use serde::Deserialize;

use super::env_str;
use super::scripts::{self, read};

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct Request {
    market: String,
    days: u32,
    provider: String,
    model: String,
    notes: String,
    language: String,
    /// A file with the limits and wishes, see [`Setup`].
    setup: Option<PathBuf>,
    /// A file with daily candles, for a market Binance does not have.
    candles: Option<PathBuf>,
    /// One of the user's scripts, and its settings as `Name=value`.
    script: Option<PathBuf>,
    set: Vec<String>,
    /// Ask nothing: score what is over and show how the roles did.
    score: bool,
    json: bool,
}

/// Beside the state of the backend, else in the user's own folder.
fn book() -> Option<PathBuf> {
    env_str("PYTHIA_ROLES_FILE").map(PathBuf::from).or_else(|| Some(super::state_file()?.with_file_name("roles.json"))).or_else(|| {
        let home = env_str(if cfg!(windows) { "USERPROFILE" } else { "HOME" })?;
        Some(PathBuf::from(home).join(".chartaurus").join("roles.json"))
    })
}

fn model(provider: &str, model: String) -> Result<LlmConfig, String> {
    let p = match provider {
        "" => Provider::ALL.into_iter().find(|p| *p != Provider::Ollama && p.configured_in_env()).unwrap_or(Provider::Ollama),
        p => Provider::parse(p).ok_or_else(|| format!("unknown provider `{p}`. Known: {}", Provider::ALL.map(Provider::id).join(", ")))?,
    };
    if !p.configured_in_env() {
        let name = if p == Provider::Custom { llm::OWN_URL } else { p.env_key() };
        return Err(format!("{} is not set up. Set {name} in the environment or in .env", p.id()));
    }
    let secs = if p.needs_key() { 120 } else { 300 };
    Ok(LlmConfig::from_env(p, model).with_job("roles").with_timeout(std::time::Duration::from_secs(secs)))
}

pub(crate) async fn run(request: &str) -> Result<(), String> {
    let r: Request = serde_json::from_str(request).map_err(|e| format!("this request cannot be read: {e}"))?;
    let budget = Budget::open(ai_budget::default_dir(), "roles");
    ai_budget::init(budget);
    let roles = Roles::new(book(), ai_budget::global());
    let binance = Binance::default();
    let bars = r.candles.as_ref().map(|p| file(&read(p)?)).transpose()?;
    // A market out of a file is never mixed up with one of an exchange.
    let market = match &bars {
        _ if r.market.is_empty() && r.score => String::new(),
        _ if r.market.trim().is_empty() => return Err("name a market, for example BTCUSDT".into()),
        Some(_) => format!("file:{}", r.market.trim()),
        None => pair(&r.market).map(|(coin, money)| format!("binance:{coin}{money}"))?,
    };
    if r.score {
        let view = settle(&roles, &binance, &market, bars.as_deref()).await?;
        if r.json {
            println!("{}", serde_json::to_string_pretty(&view).unwrap_or_default());
        } else {
            print!("{}", score(&view));
        }
        return Ok(());
    }

    let setup = match &r.setup {
        Some(p) => serde_json::from_str::<Setup>(&read(p)?).map_err(|e| format!("{}: {e}", p.display()))?,
        None => Setup::default(),
    };
    setup.check()?;
    let cfg = model(&r.provider, r.model)?;
    let (name, money) = match &bars {
        Some(_) => (r.market.trim().to_string(), "its own money"),
        None => pair(&r.market).map(|(coin, money)| (format!("{coin}/{money}"), money))?,
    };
    let bars = match bars {
        Some(b) => b,
        None => binance.days(&market["binance:".len()..]).await?,
    };
    // Before the first question, so a mistake in it costs nothing.
    let script = match &r.script {
        None => String::new(),
        Some(p) => {
            let symbol = market.split_once(':').map_or("", |(_, s)| s).to_string();
            let job = scripts::Job { name: scripts::name_of(p), text: read(p)?, set: scripts::settings(&r.set)?, market: Some(symbol), tf: "1d".into(), bars: bars.clone(), file: r.candles.is_some(), record: true, ..Default::default() };
            scripts::ask(job).await.map_err(|e| format!("{}: {e}", p.display()))?.1.says
        }
    };
    if !r.json {
        let cost = match price(cfg.provider, &cfg.model_name(), &setup) {
            Some(p) => format!(", usually about ${:.3}, at most ${:.2}", p.usual, p.most),
            None if cfg.provider == Provider::Ollama => String::new(),
            None => ", what it costs is not known here".into(),
        };
        eprintln!("{} is asked four times{cost}.", cfg.model_name());
    }
    let ask = Ask { market, name, money: money.into(), days: r.days, notes: r.notes, language: r.language, script, setup, bars, ..Ask::default() };
    let e = roles
        .ask(cfg, ask, |s| {
            if !r.json {
                eprintln!("  {} is done", title(s.role));
            }
        })
        .await?;
    if r.json {
        println!("{}", serde_json::to_string_pretty(&e).unwrap_or_default());
    } else {
        print!("{}", answer(&e));
    }
    Ok(())
}

/// Every answer that is over and whose price can be read now. One that fails is
/// tried again the next time.
async fn settle(roles: &Roles, binance: &Binance, market: &str, bars: Option<&[[f64; 6]]>) -> Result<View, String> {
    let now = chrono::Utc::now().timestamp_millis();
    let mut view = roles.view()?;
    for e in view.entries.clone().into_iter().filter(|e| e.counts && e.end.is_none() && e.due <= now) {
        let end = match (e.market.strip_prefix("binance:"), bars) {
            (Some(symbol), _) => binance.price_at(symbol, e.due).await,
            (None, Some(b)) if e.market == market => close_at(b, e.due).ok_or_else(|| "the file ends before the answer was over".into()),
            _ => Err("its candles are needed: name the market and give --candles".into()),
        };
        match end {
            Ok(p) => view = roles.settle(e.id, p)?,
            Err(why) => eprintln!("{} of {} is not scored yet: {why}", e.name, day(e.at)),
        }
    }
    Ok(view)
}

fn title(role: &str) -> &'static str {
    match role {
        "pro" => "For a higher price",
        "con" => "Against it",
        _ => "The risks",
    }
}

/// Six digits are enough for a level nobody knows better.
fn short(x: f64) -> f64 {
    format!("{x:.5e}").parse().unwrap_or(x)
}

fn day(ms: i64) -> String {
    chrono::DateTime::from_timestamp_millis(ms).map(|t| t.format("%Y-%m-%d").to_string()).unwrap_or_default()
}

fn answer(e: &Entry) -> String {
    let Some(r) = &e.report else { return String::new() };
    let mut t = format!("\n{}, {}\n{:.0}% that the price is higher on {}. Without AI, from the past alone: {:.0}%\n\n{}\n", e.name, e.price, e.p * 100.0, day(e.due), e.base * 100.0, r.summary);
    if !r.change_mind.is_empty() {
        t += &format!("What would change this view: {}\n", r.change_mind);
    }
    for (role, points) in [("pro", &r.pro), ("con", &r.con), ("risk", &r.risks)] {
        t += &format!("\n{}\n", title(role));
        points.iter().for_each(|p| t += &format!("  - {p}\n"));
    }
    if let (Some(s), Some(g)) = (r.stop, r.target) {
        t += &format!("\nThe idea would be wrong below {}. Within reach: {}\n", short(s), short(g));
    }
    t += &format!("\n{}, {} tokens", e.model, r.input_tokens + r.output_tokens);
    if let Some(c) = r.cost_usd {
        t += &format!(", about ${c:.4}");
    }
    t + ". An opinion of a language model that knows no news. It can be wrong, it is no advice, and nothing was sent.\n"
}

fn score(v: &View) -> String {
    let open = v.entries.iter().filter(|e| e.counts && e.end.is_none()).count();
    let n = v.entries.len();
    let mut t = format!("{n} answer{}, {open} still open\n", if n == 1 { "" } else { "s" });
    for s in &v.scores {
        t += &format!("{}: right {} of {} times. The rule without AI: {} of {}. ", s.model, s.right, s.leaned, s.rule_right, s.rule_leaned);
        t += match s.verdict {
            Verdict::Early => "Too early to say anything.\n",
            Verdict::Better => "So far better than the rule. That can change.\n",
            Verdict::Same => "So far no better than the rule.\n",
            Verdict::Worse => "So far worse than the rule. Do not rely on it.\n",
        };
    }
    t
}

#[cfg(test)]
mod tests {
    use super::*;
    use pythia_core::roles::Report;

    #[test]
    fn a_request_is_read_and_a_wrong_word_is_named() {
        let r: Request = serde_json::from_str(r#"{"market":"btc","days":7,"json":true}"#).unwrap();
        assert!(r.market == "btc" && r.days == 7 && r.json && !r.score);
        assert!(serde_json::from_str::<Request>(r#"{"order":"buy"}"#).is_err());
        assert!(model("nobody", String::new()).unwrap_err().contains("ollama"));
        assert_eq!(model("ollama", "m".into()).unwrap().model_name(), "m");
    }

    #[test]
    fn an_answer_reads_as_an_opinion() {
        assert_eq!([short(45_985.927_999), short(0.000_012_345_678)], [45_985.9, 0.000_012_345_7]);
        let report = Report { pro: vec!["it rose".into()], con: vec!["it fell".into()], risks: vec!["both".into()], summary: "A lean.".into(), stop: Some(90.0), target: Some(120.0), ..Report::default() };
        let e = Entry { id: 1, market: "binance:BTCUSDT".into(), name: "BTC/USDT".into(), provider: "ollama".into(), model: "m".into(), days: 7, at: 0, due: 7 * 86_400_000, price: 100.0, p: 0.58, base: 0.54, counts: true, end: None, report: Some(report) };
        let t = answer(&e);
        for s in ["58% that the price is higher on 1970-01-08", "54%", "- it rose", "below 90", "no advice", "nothing was sent"] {
            assert!(t.contains(s), "{s} is missing in {t}");
        }
    }
}
