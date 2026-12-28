//! The look of an alert, the switches, quiet hours, big moves and batching,
//! without a network.

use super::card::*;
use super::*;
use chrono::TimeZone;

fn utc(y: i32, m: u32, d: u32, h: u32, min: u32) -> i64 {
    chrono::Utc.with_ymd_and_hms(y, m, d, h, min, 0).unwrap().timestamp_millis()
}

fn tg(text: &str) -> AlertConfig {
    let mut c = AlertConfig::new("https://api.telegram.org/bot1:x/sendMessage", AlertFormat::Telegram);
    c.chat_id = Some("42".into());
    let _ = text;
    c
}

#[test]
fn numbers_have_signs_separators_and_percent() {
    assert_eq!(thousands(1234567.891, 2), "1,234,567.89");
    assert_eq!(thousands(-0.001, 2), "0.00", "no minus zero");
    assert_eq!(usd(12345.678), "$12,345.68");
    assert_eq!(usd(-12.3), "-$12.30");
    assert_eq!(signed_usd(1234.5), "+$1,234.50");
    assert_eq!(signed_usd(-87.654), "-$87.65");
    assert_eq!(signed_usd(0.0), "+$0.00");
    assert_eq!(signed_pct(1.234, 2), "+1.23 %");
    assert_eq!(signed_pct(-0.4, 1), "-0.4 %");
    assert_eq!(price(67234.1), "$67,234.10");
    assert_eq!(price(0.00001234), "$0.000012");
    assert_eq!(qty(0.01230000), "0.0123");
    assert_eq!(qty(1500.0), "1,500");
    assert_eq!(Tone::of(2.0).dot(), "🟢");
    assert_eq!(Tone::of(-2.0).dot(), "🔴");
    assert_eq!(Tone::of(0.0).dot(), "⚪");
}

#[test]
fn html_is_escaped_everywhere() {
    assert_eq!(esc("a < b & c > d"), "a &lt; b &amp; c &gt; d");
    let c = Card::new("🧪", "<script>alert(1)</script>")
        .summary("P&L <b>up</b>")
        .row(Row::new("A&B", "<1>"))
        .footer("x < y");
    let html = c.render(AlertFormat::Telegram);
    assert!(html.starts_with("<b>🧪 &lt;script&gt;alert(1)&lt;/script&gt;</b>\n"), "{html}");
    assert!(html.contains("P&amp;L &lt;b&gt;up&lt;/b&gt;"));
    assert!(html.contains("<pre>A&amp;B  &lt;1&gt;</pre>"));
    assert!(html.ends_with("<i>x &lt; y</i>"));
    // Only the tags the card itself writes remain.
    let tags: Vec<&str> = html.match_indices('<').map(|(i, _)| &html[i..i + 3]).collect();
    assert!(tags.iter().all(|t| ["<b>", "</b", "<pr", "</p", "<i>", "</i"].contains(t)), "{tags:?}");
}

#[test]
fn a_card_is_title_summary_aligned_rows_footer() {
    let c = Card::new("🛑", "Momentum stopped")
        .summary("Max loss reached.")
        .row(Row::new("Equity", usd(9412.3)))
        .row(Row::toned("P&L", format!("{} {}", signed_usd(-587.7), signed_pct(-5.877, 2)), -587.7))
        .row(Row::new("Trades", "14"))
        .footer("Chartaurus");
    let html = c.render(AlertFormat::Telegram);
    let want = "<b>🛑 Momentum stopped</b>\nMax loss reached.\n<pre>Equity         $9,412.30\nP&amp;L     -$587.70 -5.88 % 🔴\nTrades                14</pre>\n<i>Chartaurus</i>";
    assert_eq!(html, want);
    // The same card in Discord's markdown.
    let md = c.render(AlertFormat::Discord);
    assert!(md.starts_with("**🛑 Momentum stopped**\nMax loss reached.\n```\nEquity"), "{md}");
    assert!(md.ends_with("```\n*Chartaurus*"));
    assert!(c.render(AlertFormat::Slack).starts_with("*🛑 Momentum stopped*"));
}

#[test]
fn values_line_up_on_the_right() {
    let c = Card::new("📊", "t").row(Row::new("A", "$1.00")).row(Row::new("Longer label", "$12,345.00"));
    let block = c.render(AlertFormat::Discord);
    let lines: Vec<&str> = block.lines().filter(|l| l.contains('$')).collect();
    assert_eq!(lines[0].len(), lines[1].len(), "{lines:?}");
}

fn line(book: &str, buy: bool, sym: &str, q: f64, p: f64, rebalance: bool) -> TradeLine {
    TradeLine {
        book: book.into(),
        buy,
        symbol: sym.into(),
        qty: q,
        price: p,
        fee: 0.1,
        realized: if buy { 0.0 } else { 5.0 },
        rebalance,
        mode: "demo".into(),
        experiment: false,
    }
}

#[test]
fn a_fill_for_an_experiment_says_so_on_its_line_and_card() {
    let one = TradeLine { experiment: true, ..line("Memes", true, "PEPE", 1000.0, 0.01, false) };
    let ev = AlertEvent::trade("1", one.clone());
    assert!(ev.text.contains("Memes (experiment) bought"), "{}", ev.text);
    let cards = trade_cards(&[&one]);
    assert!(cards[0].title.ends_with("· experiment"), "{}", cards[0].title);
    assert!(cards[0].footer.as_deref().unwrap_or("").contains("experiment"));
    // A rebalance that mixes an experiment with a proven book marks only the experiment's coins.
    let a = TradeLine { experiment: true, ..line("Mix", true, "PEPE", 1000.0, 0.01, true) };
    let b = line("Mix", true, "BTC", 0.01, 60_000.0, true);
    let cards = trade_cards(&[&a, &b]);
    let t = cards[0].table.as_ref().unwrap();
    assert!(t.rows.iter().any(|r| r[1] == "PEPE (exp)") && t.rows.iter().any(|r| r[1] == "BTC"));
    assert!(cards[0].title.contains("experiment"));
    // In German too, from the catalog.
    let de = trade_cards_in(&[&a, &b], Lang::De);
    assert!(de[0].title.ends_with("· Experiment"), "{}", de[0].title);
    let t = de[0].table.as_ref().unwrap();
    assert!(t.rows.iter().any(|r| r[1] == "PEPE (Exp.)"));
    assert!(de[0].footer.as_deref().unwrap_or("").contains("Deflationstest"));
    // Without an experiment nothing changes.
    let plain = trade_cards(&[&b]);
    assert!(!plain[0].title.contains("experiment") && !plain[0].footer.as_deref().unwrap_or("").contains("experiment"));
}

#[test]
fn the_fills_of_a_rebalance_are_one_card_with_a_table() {
    let evs: Vec<AlertEvent> = vec![
        AlertEvent::trade("1", line("Momentum", true, "BTC", 0.01, 60_000.0, true)),
        AlertEvent::trade("2", line("Momentum", false, "ETH", 0.5, 3_000.0, true)),
        AlertEvent::trade("3", line("Momentum", true, "BTC", 0.01, 62_000.0, true)),
        AlertEvent::new(AlertKind::DataStale, "s", "quotes stale for 11 min"),
    ];
    let cards = cards_of(&evs);
    assert_eq!(cards.len(), 2, "one trade card, one stale card");
    let t = &cards[0];
    assert_eq!(t.title, "Rebalance · Momentum");
    assert_eq!(t.summary.as_deref(), Some("3 fills in 2 lines: bought $1,220.00, sold $1,500.00."));
    let table = t.table.as_ref().unwrap();
    assert_eq!(table.rows.len(), 2, "the two BTC buys are one line");
    assert_eq!(table.rows[0], vec!["Sell", "ETH", "$1,500", "$3,000.00"]);
    assert_eq!(table.rows[1], vec!["Buy", "BTC", "$1,220", "$61,000.00"]);
    let html = render_post(&cards, AlertFormat::Telegram, 4000);
    assert!(html.contains("<pre>Side Coin  Value  Avg price\nSell ETH  $1,500  $3,000.00\nBuy  BTC  $1,220 $61,000.00</pre>"), "{html}");
    assert!(html.contains("$61,000.00</pre>\n<pre>Realised  +$5.00 🟢\nFees       $0.30</pre>"), "the trades, then the totals: {html}");
    assert!(html.contains("<b>📡 Market data stale</b>\nQuotes stale for 11 min"));
}

#[test]
fn a_single_trade_is_a_short_card() {
    let ev = AlertEvent::trade("1", line("Swing", false, "SOL", 3.0, 150.0, false));
    assert_eq!(ev.category(), Some(AlertCategory::Trades));
    let html = render_post(&cards_of(&[ev]), AlertFormat::Telegram, 4000);
    assert!(html.starts_with("<b>🔴 Swing sold SOL</b>\n<pre>Amount      3 SOL\nPrice     $150.00\n"), "{html}");
    assert!(html.contains("<i>Demo: virtual money at the venue</i>"));
}

#[test]
fn a_long_post_is_fitted_without_cutting_a_tag() {
    let fills: Vec<AlertEvent> = (0..300)
        .map(|i| AlertEvent::trade(i.to_string(), line("Big", i % 2 == 0, &format!("C{i}"), 1.0, 10.0 + i as f64, true)))
        .collect();
    let mut evs = fills;
    for i in 0..40 {
        evs.push(AlertEvent::new(AlertKind::Event, format!("e{i}"), "x".repeat(200)).titled(format!("Note {i}")));
    }
    let html = compose(&tg(""), &evs, 3);
    assert!(html.chars().count() <= 4000, "{}", html.chars().count());
    assert!(html.contains(" more\n") || html.contains(" more</pre>"), "the table says how many rows were left out");
    assert!(html.contains("more alert(s) in the app"));
    assert_eq!(html.matches("<pre>").count(), html.matches("</pre>").count());
    assert_eq!(html.matches("<b>").count(), html.matches("</b>").count());
}

#[test]
fn the_compose_footer_carries_the_prefix_and_the_held_back_count() {
    let ev = AlertEvent::new(AlertKind::KillSwitch, "k", "engaged by hand. Only closing orders pass.");
    let html = compose(&tg(""), &[ev], 2);
    assert_eq!(
        html,
        "<b>🚨 Kill switch</b>\nEngaged by hand. Only closing orders pass.\n<i>2 more held back by the hourly limit · Chartaurus</i>"
    );
}

#[test]
fn telegram_bodies_use_html_parse_mode_and_too_long_falls_back_to_plain() {
    let b = AlertFormat::Telegram.body("<b>hi</b>");
    assert_eq!(b["parse_mode"], "HTML");
    assert_eq!(b["disable_web_page_preview"], true);
    let long = format!("<b>{}</b>", "x".repeat(5000));
    let b = AlertFormat::Telegram.body(&long);
    assert!(b.get("parse_mode").is_none());
    assert!(!b["text"].as_str().unwrap().contains("<b>"));
}

#[test]
fn quiet_hours_run_over_midnight_in_berlin_time() {
    let q = QuietHours::default();
    // October 15 2026: summer time, UTC+2.
    assert!(q.contains(utc(2026, 10, 15, 22, 30)), "00:30 Berlin");
    assert!(q.contains(utc(2026, 10, 15, 21, 0)), "23:00 Berlin starts it");
    assert!(!q.contains(utc(2026, 10, 15, 20, 59)), "22:59 Berlin");
    assert!(q.contains(utc(2026, 10, 16, 4, 59)), "06:59 Berlin");
    assert!(!q.contains(utc(2026, 10, 16, 5, 0)), "07:00 Berlin ends it");
    // December: winter time, UTC+1.
    assert!(q.contains(utc(2026, 12, 1, 22, 0)), "23:00 Berlin in winter");
    assert!(!q.contains(utc(2026, 12, 1, 21, 30)), "22:30 Berlin in winter");
    // Off, or a window of no length.
    let off = QuietHours { enabled: false, ..QuietHours::default() };
    assert!(!off.contains(utc(2026, 10, 15, 22, 30)));
    let none = QuietHours { start: "07:00".into(), end: "07:00".into(), ..QuietHours::default() };
    assert!(!none.contains(utc(2026, 10, 15, 5, 0)));
    // A daytime window.
    let day = QuietHours { start: "12:00".into(), end: "14:00".into(), ..QuietHours::default() };
    assert!(day.contains(utc(2026, 10, 15, 10, 30)) && !day.contains(utc(2026, 10, 15, 12, 30)));
}

#[test]
fn settings_switch_categories_and_check_what_they_are_given() {
    let mut s = AlertSettings::default();
    assert!(AlertCategory::ALL.iter().all(|c| s.enabled(*c)), "everything on by default");
    let patch: AlertSettingsPatch = serde_json::from_value(serde_json::json!({
        "categories": {"trades": false, "daily_pnl": false},
        "quietHours": {"start": "22:30"},
        "bigMoves": {"hourPct": 4.5}
    }))
    .unwrap();
    s.apply(patch).unwrap();
    assert!(!s.enabled(AlertCategory::Trades) && !s.enabled(AlertCategory::DailyPnl));
    assert!(s.enabled(AlertCategory::Risk));
    assert_eq!(s.quiet_hours.start, "22:30");
    assert_eq!(s.quiet_hours.end, "07:00");
    assert_eq!(s.big_moves.hour_pct, 4.5);
    // All or nothing: a bad field leaves everything as it was.
    let before = s.clone();
    let bad: AlertSettingsPatch =
        serde_json::from_value(serde_json::json!({"categories": {"risk": false, "nope": true}})).unwrap();
    assert!(s.apply(bad).unwrap_err().contains("nope"));
    let bad: AlertSettingsPatch = serde_json::from_value(serde_json::json!({"quietHours": {"end": "25:00"}})).unwrap();
    assert!(s.apply(bad).is_err());
    let bad: AlertSettingsPatch = serde_json::from_value(serde_json::json!({"quietHours": {"timezone": "Mars/Base"}})).unwrap();
    assert!(s.apply(bad).is_err());
    let bad: AlertSettingsPatch = serde_json::from_value(serde_json::json!({"bigMoves": {"dayPct": 0}})).unwrap();
    assert!(s.apply(bad).is_err());
    assert_eq!(s, before);
    assert!(serde_json::from_value::<AlertSettingsPatch>(serde_json::json!({"color": "red"})).is_err());
    // The view lists every category with its switch.
    let v = s.view(utc(2026, 10, 15, 12, 0));
    assert_eq!(v["categories"].as_array().unwrap().len(), 15);
    assert_eq!(v["categories"][0]["id"], "trades");
    assert_eq!(v["categories"][0]["on"], false);
    assert_eq!(v["quietNow"], false);
    // Saved and read back.
    let back: AlertSettings = serde_json::from_str(&serde_json::to_string(&s).unwrap()).unwrap();
    assert_eq!(back, s);
    let empty: AlertSettings = serde_json::from_str("{}").unwrap();
    assert_eq!(empty, AlertSettings::default());
}

#[test]
fn sorting_follows_switches_mute_and_quiet_hours_and_urgent_always_goes() {
    let mut s = AlertSettings::default();
    s.categories.insert("venue".into(), false);
    let night = utc(2026, 10, 15, 23, 0);
    let day = utc(2026, 10, 15, 10, 0);
    let evs = || {
        vec![
            AlertEvent::new(AlertKind::DataStale, "a", "stale"),
            AlertEvent::new(AlertKind::KillSwitch, "b", "engaged"),
            AlertEvent::new(AlertKind::AutopilotStarted, "c", "started"),
            AlertEvent::new(AlertKind::Event, "d", "a lab job").in_category(AlertCategory::Studies).urgent(),
        ]
    };
    let r = sort_events(evs(), &s, false, day);
    assert_eq!(r.off, 1, "venue is off");
    assert_eq!(r.send.len(), 3);
    let r = sort_events(evs(), &s, false, night);
    assert_eq!(r.send.iter().map(|e| e.kind).collect::<Vec<_>>(), vec![AlertKind::KillSwitch, AlertKind::Event]);
    assert_eq!(r.quiet.len(), 1);
    let r = sort_events(evs(), &s, true, day);
    assert_eq!(r.muted.len(), 1);
    assert_eq!(r.send.len(), 2);
    // The kill switch goes out even with its category off.
    s.categories.insert("risk".into(), false);
    assert_eq!(sort_events(evs(), &s, false, day).send[0].kind, AlertKind::KillSwitch);
}

#[test]
fn the_morning_note_sums_up_what_was_held() {
    let s = AlertSettings::default();
    let mut night = Overnight::default();
    let t0 = utc(2026, 10, 15, 22, 5);
    // A rebalance of 12 fills (9 sells, 3 buys) and two big moves.
    for i in 0..12 {
        let buy = i >= 9;
        let t = TradeLine { fee: 0.175, ..line("Test · TSMOM tranches", buy, "ETH", 0.1, 1_000.0 + i as f64, true) };
        night.hold(&AlertEvent::trade(i.to_string(), t), t0 + i * 60_000, Lang::En);
    }
    night.hold(&AlertEvent::new(AlertKind::BigMove, "m1", "x").titled("BTC +4.1 % in 1 h"), t0, Lang::En);
    night.hold(&AlertEvent::new(AlertKind::BigMove, "m2", "x").titled("ETH -5.0 % in 1 h"), t0, Lang::En);
    night.hold(&AlertEvent::new(AlertKind::Event, "e", "x").titled("New on Kraken: ZK").in_category(AlertCategory::Listings), t0, Lang::En);
    assert_eq!(night.count(), 15);
    let html = compose(&tg(""), &[overnight_event(&night, &s)], 0);
    assert!(html.starts_with("<b>🌙 Quiet hours are over</b>\n15 alerts were held back from 23:00 to 07:00. Urgent ones went out at once.\n"), "{html}");
    assert!(
        html.contains("\nTest · TSMOM tranches: rebalance, 9 sells, 3 buys, sold $904, bought $303, fees $2.10, realised +$45.00\n"),
        "{html}"
    );
    assert!(html.contains("\nBig move: 2, the last ETH -5.0 % in 1 h\n"), "{html}");
    assert!(html.contains("\nListings: New on Kraken: ZK\n<i>Chartaurus</i>"), "{html}");
    // In German.
    let de = compose_in(&tg(""), &[overnight_event(&night, &s)], 0, Lang::De);
    assert!(de.contains("Test · TSMOM tranches: Umschichtung, 9 Verkäufe, 3 Käufe, verkauft 904 $, gekauft 303 $, Gebühren 2,10 $"), "{de}");
    assert!(de.contains("Starke Bewegung: 2, zuletzt ETH -5.0 % in 1 h") && de.contains("Neue Listungen: New on Kraken: ZK"), "{de}");
}

#[test]
fn the_fills_of_one_autopilot_wait_until_it_is_quiet() {
    let (quiet, max) = (150_000, 600_000);
    let mut b = FillBuffer::default();
    let t0 = utc(2026, 10, 21, 9, 12);
    // 14 partial fills in 9 minutes, one every 40 s; another autopilot once.
    for i in 0..14 {
        b.add(AlertEvent::trade(i.to_string(), line("Tranches", i % 3 == 0, "ETH", 0.1, 1_000.0, true)), t0 + i * 40_000);
        assert!(b.due(t0 + i * 40_000, quiet, max).is_empty(), "still coming");
    }
    b.add(AlertEvent::trade("x", line("Swing", true, "SOL", 1.0, 150.0, false)), t0 + 13 * 40_000);
    let last = t0 + 13 * 40_000;
    assert_eq!(b.next_due(quiet, max), Some(t0 + max), "the first book is due at ten minutes at the latest");
    // Ten minutes after its first fill the first book goes, quiet or not.
    let first = b.due(t0 + max, quiet, max);
    assert_eq!(first.len(), 14);
    assert_eq!(b.len(), 1);
    assert!(b.due(last + quiet - 1, quiet, max).is_empty());
    let second = b.due(last + quiet, quiet, max);
    assert_eq!(second.len(), 1, "the other autopilot after its own quiet time");
    assert!(b.is_empty());
    // One card for the 14.
    let cards = cards_of(&first);
    assert_eq!(cards.len(), 1);
    assert_eq!(cards[0].title, "Rebalance · Tranches");
    assert!(cards[0].summary.as_deref().unwrap().starts_with("14 fills in 2 lines: bought $500.00, sold $900.00."));
    // Nothing is lost: a full book goes out at once, the rest on shutdown.
    for i in 0..FILLS_MAX {
        b.add(AlertEvent::trade(i.to_string(), line("Busy", true, "BTC", 0.001, 60_000.0, true)), t0);
    }
    b.add(AlertEvent::trade("y", line("Calm", true, "BTC", 0.001, 60_000.0, true)), t0);
    assert_eq!(b.due(t0, quiet, max).len(), FILLS_MAX);
    assert_eq!(b.drain().len(), 1);
    assert!(FillBuffer::takes(&AlertEvent::trade("z", line("A", true, "BTC", 1.0, 1.0, true))));
    assert!(!FillBuffer::takes(&AlertEvent::new(AlertKind::KillSwitch, "k", "x")));
}

#[test]
fn big_moves_need_history_and_are_said_once() {
    let mut w = MoveWatch::default();
    let t0 = utc(2026, 10, 15, 10, 0);
    let coin = |v: f64| MoveInput {
        key: "crypto:BTC/USD".into(),
        label: "BTC".into(),
        held_by: "Momentum".into(),
        subject: MoveSubject::Coin,
        value: v,
    };
    // 30 minutes of history is not an hour: no alert even for a jump.
    for m in 0..=30 {
        let v = if m == 30 { 105.0 } else { 100.0 };
        assert!(w.check(&[coin(v)], 3.0, 8.0, t0 + m * 60_000).is_empty());
    }
    for m in 31..=60 {
        let out = w.check(&[coin(100.0)], 3.0, 8.0, t0 + m * 60_000);
        assert!(out.is_empty());
    }
    let out = w.check(&[coin(104.0)], 3.0, 8.0, t0 + 61 * 60_000);
    assert_eq!(out.len(), 1);
    let ev = &out[0];
    assert_eq!(ev.kind, AlertKind::BigMove);
    assert_eq!(ev.category(), Some(AlertCategory::BigMoves));
    assert_eq!(ev.title.as_deref(), Some("BTC +4.0 % in 1 h"));
    assert_eq!(ev.emoji.as_deref(), Some("📈"));
    assert!(!ev.is_urgent());
    // Still up: not said again; up another full threshold: said again.
    assert!(w.check(&[coin(105.0)], 3.0, 8.0, t0 + 62 * 60_000).is_empty());
    let out = w.check(&[coin(108.0)], 3.0, 8.0, t0 + 63 * 60_000);
    assert_eq!(out.len(), 1);
    assert!(out[0].title.as_deref().unwrap().starts_with("BTC +8.0 %"));
}

#[test]
fn an_autopilot_falling_twice_the_threshold_is_urgent() {
    let mut w = MoveWatch::default();
    let t0 = utc(2026, 10, 15, 10, 0);
    let eq = |v: f64| MoveInput {
        key: "ap:a1".into(),
        label: "Momentum".into(),
        held_by: String::new(),
        subject: MoveSubject::Equity,
        value: v,
    };
    for m in 0..=60 {
        w.check(&[eq(1000.0)], 3.0, 8.0, t0 + m * 60_000);
    }
    let out = w.check(&[eq(930.0)], 3.0, 8.0, t0 + 61 * 60_000);
    assert_eq!(out.len(), 1);
    assert_eq!(out[0].title.as_deref(), Some("Momentum equity -7.0 % in 1 h"));
    assert_eq!(out[0].emoji.as_deref(), Some("📉"));
    assert!(out[0].is_urgent(), "7 % is more than twice 3 %");
}

#[test]
fn photo_bodies_are_multipart_with_the_caption_in_html() {
    let png = [0x89, b'P', b'N', b'G', 1, 2, 3];
    let b = photo_body("42", "<b>Daily</b>", &png, "XYZ");
    let s = String::from_utf8_lossy(&b);
    assert!(s.starts_with("--XYZ\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n42\r\n"));
    assert!(s.contains("name=\"caption\"\r\n\r\n<b>Daily</b>\r\n"));
    assert!(s.contains("name=\"parse_mode\"\r\n\r\nHTML\r\n"));
    assert!(s.contains("filename=\"chart.png\"\r\nContent-Type: image/png\r\n\r\n"));
    assert!(s.ends_with("\r\n--XYZ--\r\n"));
    let cfg = tg("");
    assert_eq!(cfg.photo_url(), "https://api.telegram.org/bot1:x/sendPhoto");
}

#[test]
fn plain_takes_the_markup_out() {
    assert_eq!(plain("<b>🚨 Kill &amp; switch</b>\n<pre>a &lt; b</pre>"), "🚨 Kill & switch\na < b");
}
