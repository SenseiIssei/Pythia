use std::sync::Arc;

use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

use super::*;

type Got = Arc<Mutex<Vec<Value>>>;

/// A stand-in for a model: `say` answers what it was sent; null never answers.
async fn model(say: fn(&str) -> Value) -> (String, Got) {
    let l = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let base = format!("http://{}", l.local_addr().unwrap());
    let got: Got = Default::default();
    let rec = got.clone();
    tokio::spawn(async move {
        loop {
            let (mut c, _) = l.accept().await.unwrap();
            let rec = rec.clone();
            tokio::spawn(async move {
                let mut buf = Vec::new();
                let body: Value = loop {
                    let mut chunk = [0u8; 8192];
                    let n = c.read(&mut chunk).await.unwrap();
                    assert!(n > 0);
                    buf.extend_from_slice(&chunk[..n]);
                    let Some(end) = buf.windows(4).position(|w| w == b"\r\n\r\n") else { continue };
                    let head = String::from_utf8_lossy(&buf[..end]).to_lowercase();
                    let len: usize = head.lines().find_map(|l| l.strip_prefix("content-length:")).unwrap().trim().parse().unwrap();
                    if buf.len() >= end + 4 + len {
                        break serde_json::from_slice(&buf[end + 4..end + 4 + len]).unwrap();
                    }
                };
                let text = body.to_string();
                let answer = say(&text);
                rec.lock().unwrap().push(body);
                if answer.is_null() {
                    return std::future::pending().await;
                }
                let words = answer.as_str().map(str::to_string).unwrap_or_else(|| answer.to_string());
                let openai = !text.contains("\"system\":");
                let out = if openai {
                    json!({ "choices": [{ "finish_reason": "stop", "message": { "content": words } }], "usage": { "prompt_tokens": 50, "completion_tokens": 5 } })
                } else {
                    json!({ "model": "m", "stop_reason": "end_turn", "content": [{ "type": "text", "text": words }], "usage": { "input_tokens": 100, "output_tokens": 10 } })
                }
                .to_string();
                let _ = c.write_all(format!("HTTP/1.1 200 OK\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{out}", out.len()).as_bytes()).await;
            });
        }
    });
    (base, got)
}

fn role(sent: &str) -> &'static str {
    ["speaks for a HIGHER", "speaks AGAINST", "role: the risk", "role: sum up"].into_iter().find(|r| sent.contains(r)).unwrap()
}

fn fine(sent: &str) -> Value {
    match role(sent) {
        "speaks for a HIGHER" => json!({ "points": ["it rose 5%", "volume is up"] }),
        "speaks AGAINST" => json!({ "points": ["RSI is 80"] }),
        "role: the risk" => json!({ "points": ["it fell 40% before", "", "x", "y", "z", "too many"] }),
        _ => json!({ "summary": "A slight lean up.", "changeMind": "A close below 90.", "probabilityUp": 0.583, "stop": 155.0, "target": 165.0 }),
    }
}

/// 200 days that rise from 100 by a third of a percent and fall back every third day.
fn ask() -> Ask {
    let now = chrono::Utc::now().timestamp_millis();
    let bars = (0..200)
        .map(|i| {
            let c = 160.0 + f64::from(i % 3) - f64::from(199 - i) * 0.3;
            [(now - i64::from(199 - i) * DAY) as f64, c, c + 1.0, c - 1.0, c, 1_000.0]
        })
        .collect();
    Ask { market: "binance:BTCUSDT".into(), name: "BTC/USDT".into(), money: "USDT".into(), days: 7, language: "Deutsch".into(), bars, ..Ask::default() }
}

fn roles(file: Option<PathBuf>) -> Roles {
    Roles::new(file, Box::leak(Box::new(Budget::open(None, "test"))))
}

fn cfg(base: &str) -> LlmConfig {
    LlmConfig::new(Provider::Anthropic, "", "test-key").with_base_url(base).with_job("roles")
}

fn place(name: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("roles-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    d.join("roles.json")
}

#[tokio::test]
async fn four_roles_answer_and_the_two_sides_do_not_see_each_other() {
    let r = roles(None);
    let (base, got) = model(fine).await;
    let steps = Mutex::new(Vec::new());
    let e = r.ask(cfg(&base), Ask { notes: "I hold some".into(), ..ask() }, |s| steps.lock().unwrap().push(s.role)).await.unwrap();
    let t = e.report.clone().unwrap();
    assert_eq!((t.pro.len(), t.con.len(), t.risks.len()), (2, 1, 4), "empty points are gone and the rest is cut");
    assert_eq!((e.p, e.days, e.counts, t.stop, t.target), (0.58, 7, true, Some(155.0), Some(165.0)));
    assert_eq!((t.input_tokens, t.output_tokens), (400, 40));
    assert!(t.cost_usd.unwrap() > 0.0 && r.budget.recent(9).len() == 4, "every call is in the ledger");
    let mut steps = steps.into_inner().unwrap();
    steps[..2].sort();
    assert_eq!(steps, ["con", "pro", "risk"]);

    let got = got.lock().unwrap();
    assert_eq!(got.len(), 4);
    let sent = |what: &str| got.iter().map(Value::to_string).find(|b| role(b) == what).unwrap();
    for side in ["speaks for a HIGHER", "speaks AGAINST"] {
        let s = sent(side);
        assert!(!s.contains("RSI is 80") && !s.contains("it rose 5%"), "a side saw the other");
        assert!(s.contains("I hold some") && s.contains("Deutsch"));
    }
    assert!(sent("role: the risk").contains("RSI is 80"));
    assert!(sent("role: sum up").contains("it fell 40% before"));
    assert!(got.iter().all(|b| b.get("tools").is_none()), "no role has a tool");
}

#[tokio::test]
async fn the_user_sets_the_limits_and_the_rules_stay() {
    let r = roles(None);
    let (base, got) = model(fine).await;
    let setup = Setup { points: 2, max_tokens: 1_500, pro: "the weekly trend".into(), sum: "be short".into(), ..Setup::default() };
    let a = Ask { setup: setup.clone(), script: "Supertrend: 92 below the price".into(), ..ask() };
    let t = r.ask(cfg(&base), a, |_| {}).await.unwrap().report.unwrap();
    assert_eq!(t.risks.len(), 2, "cut to what the user set");
    assert!(t.facts.contains("Supertrend: 92"), "the page shows what was sent");
    let got = got.lock().unwrap();
    for b in got.iter() {
        let s = b.to_string();
        assert!(b["max_tokens"] == 1_500 && s.contains("You are one of four roles") && s.contains("Supertrend: 92"), "{s}");
        assert_eq!((s.contains("the weekly trend"), s.contains("be short")), (role(&s) == "speaks for a HIGHER", role(&s) == "role: sum up"), "each role hears only its own");
    }
    assert!(price(Provider::Anthropic, "", &setup).unwrap().most < price(Provider::Anthropic, "", &Setup::default()).unwrap().most);

    let d = Setup::default;
    for bad in [Setup { points: 9, ..d() }, Setup { max_tokens: 99, ..d() }, Setup { minutes: 121, ..d() }, Setup { risk: "x".repeat(601), ..d() }] {
        assert!(r.ask(cfg(&base), Ask { setup: bad, ..ask() }, |_| {}).await.is_err());
    }
    assert_eq!([d().patience(true), d().patience(false), Setup { minutes: 2, ..d() }.patience(true)], [PATIENCE_AT_HOME, PATIENCE, Duration::from_secs(120)]);
    assert_eq!(serde_json::from_str::<Setup>("{}").unwrap(), d());
    assert_eq!(serde_json::from_str::<Setup>(include_str!("../../../cli/src/roles.json")).unwrap(), d(), "what the terminal prints");
    assert!(serde_json::from_str::<Setup>(r#"{"point":3}"#).is_err(), "a typing mistake is named");
}

#[tokio::test]
async fn another_provider_gets_the_shape_in_words_and_no_made_up_price() {
    let r = roles(None);
    let (base, got) = model(fine).await;
    let e = r.ask(LlmConfig::new(Provider::Custom, "small", "").with_base_url(&base), ask(), |_| {}).await.unwrap();
    assert_eq!((e.provider.as_str(), e.model.as_str()), ("custom", "small"));
    assert_eq!(e.report.unwrap().cost_usd, None);
    assert!(got.lock().unwrap()[0].to_string().contains("JSON schema"));
    assert_eq!(price(Provider::Custom, "small", &Setup::default()), None);
    assert_eq!(price(Provider::Anthropic, "nobody-knows-it", &Setup::default()), None);
    let p = price(Provider::Anthropic, "", &Setup::default()).unwrap();
    assert!(p.usual > 0.0 && p.usual < p.most, "{p:?}");
}

#[tokio::test]
async fn an_answer_that_is_no_answer_is_not_kept() {
    let r = roles(None);
    let bad: [fn(&str) -> Value; 4] = [
        |_| json!("I would rather not"),
        |_| json!({ "points": [] }),
        |s| if role(s) == "role: sum up" { json!({ "summary": "x", "probabilityUp": 480 }) } else { fine(s) },
        |s| if role(s) == "role: sum up" { json!({ "summary": " ", "probabilityUp": 0.5 }) } else { fine(s) },
    ];
    for say in bad {
        let (base, _) = model(say).await;
        let e = r.ask(cfg(&base), ask(), |_| {}).await.unwrap_err();
        assert!(e.contains("Try again"), "{e}");
    }
    assert!(r.view().unwrap().entries.is_empty());
}

#[tokio::test]
async fn stop_ends_it_and_the_next_question_works() {
    let r = Arc::new(roles(None));
    let (base, got) = model(|_| Value::Null).await;
    let (r2, c) = (r.clone(), cfg(&base));
    let work = tokio::spawn(async move { r2.ask(c, ask(), |_| {}).await });
    while got.lock().unwrap().len() < 2 {
        tokio::time::sleep(Duration::from_millis(5)).await;
    }
    assert!(r.ask(cfg(&base), ask(), |_| {}).await.unwrap_err().contains("still works"));
    r.stop();
    assert_eq!(work.await.unwrap().unwrap_err(), "stopped");
    let (base, _) = model(fine).await;
    assert!(r.ask(cfg(&base), ask(), |_| {}).await.is_ok());
}

#[tokio::test]
async fn nothing_is_sent_when_the_budget_cannot_carry_all_four() {
    let r = roles(None);
    let (base, got) = model(fine).await;
    r.budget.set_caps(ai_budget::Caps { daily_usd: most(&cfg(&base).model_name(), &Setup::default()) * 0.9, ..r.budget.caps() }).unwrap();
    assert!(r.ask(cfg(&base), ask(), |_| {}).await.unwrap_err().contains("budget"));
    assert!(got.lock().unwrap().is_empty());
}

#[test]
fn the_facts_are_worked_out_right() {
    let now = chrono::Utc::now().timestamp_millis();
    let a = ask();
    let f = Facts::from(&a, now).unwrap();
    // By hand: seven days on, i % 3 moves by +1, +1 or -2, and the trend adds 2.1.
    let up = (0..193).filter(|i| f64::from((i + 7) % 3 - i % 3) + 2.1 > 1e-9).count();
    assert!((f.base - up as f64 / 193.0).abs() < 1e-9, "{} against {up}", f.base);
    assert_eq!(f.price, 161.0);
    assert!(f.text.contains("LAST PRICE: 161\n") && f.text.contains("193 overlapping"), "{}", f.text);
    let bad = [
        Ask { days: 3, ..a.clone() },
        Ask { bars: a.bars[150..].to_vec(), ..a.clone() },
        Ask { bars: a.bars[..150].to_vec(), ..a.clone() },
        Ask { bars: a.bars.iter().rev().copied().collect(), ..a.clone() },
        Ask { bars: a.bars.iter().map(|b| [b[0], b[1], b[2], b[3], f64::NAN, b[5]]).collect(), ..a.clone() },
        Ask { notes: "x".repeat(MAX_NOTES + 1), ..a.clone() },
    ];
    assert!(bad.iter().all(|a| Facts::from(a, now).is_err()));
}

#[test]
fn levels_on_the_wrong_side_or_out_of_reach_are_dropped() {
    let f = Facts { text: String::new(), price: 100.0, base: 0.5, large: 0.1 };
    assert_eq!(f.levels(Some(90.0), Some(120.0)), (Some(90.0), Some(120.0)));
    for (s, t) in [(Some(101.0), Some(120.0)), (Some(90.0), Some(99.0)), (Some(10.0), Some(120.0)), (Some(90.0), Some(500.0)), (None, Some(120.0))] {
        assert_eq!(f.levels(s, t), (None, None));
    }
}

#[test]
fn numbers_are_read_and_written_plainly() {
    assert_eq!([num(161.0), num(98_765.4321), num(0.000012345678), num(1_234_567.0)], ["161", "98765.4", "0.0000123457", "1234567"]);
    assert_eq!([json!(0.583), json!("62%"), json!(1.0), json!(0)].map(|v| probability(&v)), [Some(0.58), Some(0.62), Some(0.99), Some(0.01)]);
    assert_eq!([json!(480), json!(-0.1), json!("soon"), json!(null)].map(|v| probability(&v)), [None; 4]);
}

fn entry(id: u64, p: f64, base: f64, end: Option<f64>) -> Entry {
    Entry { id, market: "m".into(), name: "M".into(), provider: "x".into(), model: "a".into(), days: 1, at: 0, due: 1, price: 100.0, p, base, counts: true, end, report: None }
}

#[test]
fn the_score_compares_with_the_rule_and_waits_for_enough_answers() {
    let few: Vec<Entry> = (0..29).map(|i| entry(i, 0.9, 0.5, Some(110.0))).collect();
    let s = &scores(&few)[0];
    assert_eq!((s.scored, s.leaned, s.right, s.rule_leaned, s.verdict), (29, 29, 29, 0, Verdict::Early));
    assert!((s.error - 0.01).abs() < 1e-9 && (s.rule_error - 0.25).abs() < 1e-9);
    let many = |p: f64, base: f64| scores(&(0..40).map(|i| entry(i, p, base, Some(if i % 2 == 0 { 110.0 } else { 90.0 }))).collect::<Vec<_>>())[0].verdict;
    assert_eq!((many(0.5, 0.5), many(0.6, 0.5)), (Verdict::Same, Verdict::Same));
    assert_eq!((many(0.99, 0.5), many(0.5, 0.99)), (Verdict::Worse, Verdict::Better));
    // Open, not counted, and a price that stood still.
    let none = [entry(1, 0.9, 0.5, None), Entry { counts: false, ..entry(2, 0.9, 0.5, Some(110.0)) }, entry(3, 0.9, 0.5, Some(100.0))];
    assert!(scores(&none).is_empty());
}

#[tokio::test]
async fn asking_again_counts_once_and_an_answer_is_scored_once_and_not_early() {
    let file = place("score");
    let r = roles(Some(file.clone()));
    let (base, _) = model(fine).await;
    let first = r.ask(cfg(&base), ask(), |_| {}).await.unwrap();
    let again = r.ask(cfg(&base), ask(), |_| {}).await.unwrap();
    let other = r.ask(cfg(&base), Ask { days: 30, ..ask() }, |_| {}).await.unwrap();
    assert_eq!((first.counts, again.counts, other.counts), (true, false, true));
    assert!(r.settle(first.id, 100.0).is_err(), "its time is not over");

    // As if the week were over.
    let mut book: Vec<Entry> = serde_json::from_slice(&std::fs::read(&file).unwrap()).unwrap();
    book[0].due = 1_000 + chrono::Utc::now().timestamp_millis() - DAY;
    std::fs::write(&file, serde_json::to_vec(&book).unwrap()).unwrap();
    let r = roles(Some(file.clone()));
    assert!(r.settle(first.id, f64::NAN).is_err() && r.settle(99, 100.0).is_err());
    let v = r.settle(first.id, 170.0).unwrap();
    assert_eq!((v.scores[0].scored, v.scores[0].right, v.entries.len()), (1, 1, 3));
    assert!(r.settle(first.id, 10.0).is_err(), "only once");
    assert!(r.clear().unwrap().entries.is_empty());
    assert_eq!(std::fs::read(&file).unwrap(), b"[]");
    std::fs::remove_dir_all(file.parent().unwrap()).unwrap();
}

#[test]
fn the_book_stays_small_and_a_broken_one_is_put_aside() {
    let file = place("book");
    let r = roles(Some(file.clone()));
    let now = chrono::Utc::now().timestamp_millis();
    r.change(|b| {
        b.push(Entry { due: now - FORGET - DAY, ..entry(1, 0.5, 0.5, None) });
        b.extend((2..700).map(|i| Entry { due: now + DAY, report: Some(Report::default()), ..entry(i, 0.5, 0.5, None) }));
        Ok(())
    })
    .unwrap();
    let v = r.view().unwrap();
    assert_eq!((v.entries.len(), v.entries[0].id, v.entries.iter().filter(|e| e.report.is_some()).count()), (KEEP, 699, TEXTS));
    std::fs::write(&file, b"{oops").unwrap();
    let r = roles(Some(file.clone()));
    assert!(r.view().unwrap().entries.is_empty() && file.with_extension("json.unreadable").exists());
    std::fs::remove_dir_all(file.parent().unwrap()).unwrap();
}
