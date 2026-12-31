//! Chartaurus native shell (Tauri v2). Hosts the persistent engine daemon: a Tokio
//! task ticks the engine ~every 1.5s, periodically refreshes real read-only
//! market data (Polymarket, Alpaca; crypto through `pythia_core::feeds` with
//! failover across venues), and pushes the `EngineState` to the UI over the
//! `engine://state` event once a tick while the window is on screen (see
//! push.rs). Mutations arrive as commands (see commands.rs).
//!
//! The `connectors` module is the Phase-2 live-execution scaffold; it compiles
//! but is not yet driven, hence the crate-level dead_code allowance.
#![allow(dead_code)]

mod commands;
mod persist;
mod push;
mod rest;
mod state;
mod mcp;
mod stocks;
mod world;
mod ticket;
mod tray;

use pythia_core::background::Background;
use pythia_core::{alerts, execution, marketdata};
use state::AppState;
use std::time::Duration;
use tauri::Manager;

/// Be the small MCP program if this was started as `chartaurus mcp`.
pub fn run_if_asked() {
    pythia_core::mcp::serve::run_if_asked(pythia_core::mcp::serve::Host::Desktop);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // Two at once would trade twice and save over each other: a second
        // start shows the window of the first and ends. Has to come first.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| tray::show_main(app)))
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_dialog::init())
        .manage(AppState::default())
        .manage(pythia_core::ml::new_shared())
        .manage(rest::Resting::default())
        .on_window_event(|window, event| {
            // Closing the window hides it to the tray so the engine keeps
            // running; the tray's Quit item is the real exit.
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                persist::save(window.app_handle());
                let _ = window.hide();
                api.prevent_close();
            }
            // Nothing is pushed while the window is in the tray or minimised:
            // back on screen it gets the whole state at once.
            if let tauri::WindowEvent::Focused(_) | tauri::WindowEvent::Resized(_) = event {
                rest::follow(window.app_handle());
            }
            if let tauri::WindowEvent::Focused(true) = event {
                commands::push_state(window.app_handle());
            }
        })
        .setup(|app| {
            tray::build_tray(&app.handle().clone())?;
            // Recalibrated costs, if the user has any: `PYTHIA_COSTS_FILE`, or
            // `costs.json` in the app's data directory. Otherwise the defaults
            // compiled in from `config/costs.json` stand.
            let costs_file = std::env::var("PYTHIA_COSTS_FILE")
                .ok()
                .map(std::path::PathBuf::from)
                .or_else(|| app.path().app_data_dir().ok().map(|d| d.join("costs.json")))
                .filter(|p| p.exists());
            if let Some(path) = costs_file {
                if let Err(e) = pythia_core::costs::load_file(&path) {
                    eprintln!("ignoring cost file: {e}");
                }
            }
            // The Claude API budget: this machine's ledger in the app's data
            // directory, plus the server's (read only) when the lab data is
            // synced here, so the two stay under one set of caps.
            let ai_dir = app.path().app_data_dir().ok().map(|d| d.join("ai"));
            let mut budget = pythia_core::ai_budget::Budget::open(ai_dir, "desktop");
            if let Some(d) = pythia_core::labview::data_dir() {
                budget = budget.with_mirror(d.join("ai").join("ledger.jsonl"));
            }
            pythia_core::ai_budget::init(budget);
            // MCP servers the user added; none runs before it is used.
            let mcp_file = app.path().app_data_dir().ok().map(|d| d.join("mcp.json"));
            let hub: mcp::Hub = std::sync::Arc::new(pythia_core::mcp::McpHub::new(mcp_file, true));
            app.manage(hub.clone());
            // AI programs that may read here, if the user switched that on.
            let desk = pythia_core::mcp::desk::Desk::new(app.state::<AppState>().engine.clone(), hub.clone(), pythia_core::mcp::serve::Host::Desktop);
            app.manage(pythia_core::mcp::own::Assistant::new(desk.clone(), hub, pythia_core::ai_budget::global()));
            app.manage(desk.clone());
            let roles_file = app.path().app_data_dir().ok().map(|d| d.join("roles.json"));
            app.manage(pythia_core::roles::Roles::new(roles_file, pythia_core::ai_budget::global()));
            tauri::async_runtime::spawn(async move { desk.apply().await });
            // Resume any previously saved daemon state.
            persist::load(app.handle());
            // Reflect which venues already have keys in the vault.
            commands::refresh_connected(app.state::<AppState>().inner());
            commands::refresh_webhook(app.state::<AppState>().inner());
            let handle = app.handle().clone();
            // The engine daemon. Runs for the app's lifetime, independent of
            // whether any window is focused.
            tauri::async_runtime::spawn(async move {
                let mut interval = tokio::time::interval(Duration::from_millis(1500));
                // After a slow answer: go on at the normal pace, no burst of ticks.
                interval.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Delay);
                let mut n: u64 = 0;
                let mut sent = push::Sent::default();
                let [mut quotes, mut bars, mut broker, mut posting, mut saving]: [Background; 5] = Default::default();
                let Some(orders_wait) = handle.try_state::<AppState>().map(|st| st.engine.lock().unwrap().orders_wait()) else { return };
                loop {
                    // An order that no tick brought (a stop at a new price, one
                    // placed by hand) goes out at once; the ticks keep their pace.
                    let tick = tokio::select! {
                        _ = interval.tick() => true,
                        _ = orders_wait.notified() => false,
                    };
                    n += u64::from(tick);
                    // Network refreshes run beside the ticks, so that a slow
                    // answer holds up no stop. The very first is waited for: a
                    // restored position is not valued before its market has a price.
                    let first = n == 1;

                    // Clone the shared handles out and drop the Tauri state
                    // guard immediately: nothing below may hold it across an
                    // await.
                    let (engine, creds, webhook) = {
                        let Some(st) = handle.try_state::<AppState>() else { continue };
                        let engine = st.engine.clone();
                        let creds = commands::credentials(st.inner());
                        let webhook = st.webhook.lock().unwrap().clone();
                        (engine, creds, webhook)
                    };

                    // Market-data credentials for the selected endpoint, from
                    // the cached set (refreshed whenever keys are saved), so
                    // keys added in Settings take effect without a restart.
                    let paper = engine.lock().unwrap().live_config().paper;
                    let alpaca_keys = || commands::alpaca_data_keys(&creds, paper);

                    // Refresh real read-only feeds periodically (and on first
                    // tick). Crypto quotes, candles and books come from the
                    // feed runner spawned below, with failover across venues.
                    if tick && n % 8 == 1 {
                        // Real equity quotes when Alpaca keys are in the vault
                        // (otherwise those markets stay on the simulator).
                        let (id, secret) = alpaca_keys();
                        let engine = engine.clone();
                        let work = async move {
                            let feed = commands::get_prefs().alpaca_feed;
                            // The engine's shares, those added from the search included.
                            let shares = engine.lock().unwrap().alpaca_equity_symbols();
                            // Alpaca's crypto data is public: real prices even without keys.
                            let (poly, mut alpaca, crypto) = tokio::join!(
                                marketdata::fetch_polymarket(),
                                marketdata::fetch_alpaca_for(&id, &secret, &feed, &shares),
                                marketdata::fetch_alpaca_crypto()
                            );
                            alpaca.extend(crypto);
                            let mut e = engine.lock().unwrap();
                            e.apply_polymarket(&poly);
                            e.apply_alpaca(&alpaca);
                            e.check_levels();
                        };
                        if first { work.await } else { quotes.start(work) }
                    }

                    // Candle history for the Alpaca markets: the series their
                    // indicators actually run on. Crypto candles come from the
                    // feed runner.
                    if tick && n % 40 == 1 {
                        let (id, secret) = alpaca_keys();
                        let engine = engine.clone();
                        let work = async move {
                            let p = commands::get_prefs();
                            let shares = engine.lock().unwrap().alpaca_equity_symbols();
                            // Three days: crypto never closes, so ten days of small
                            // bars would overrun the single page fetched.
                            let (mut series, crypto) = tokio::join!(
                                marketdata::fetch_alpaca_bars_for(&id, &secret, &p.alpaca_feed, &p.bar_timeframe, 10, &shares),
                                marketdata::fetch_alpaca_crypto_bars(&p.bar_timeframe, 3)
                            );
                            series.extend(crypto);
                            if !series.is_empty() {
                                engine.lock().unwrap().apply_bars(&series);
                            }
                        };
                        if first { work.await } else { bars.start(work) }
                    }

                    // Session + account state. Live equity entries are blocked
                    // until this is fresh, so it must beat the engine's
                    // five-minute staleness window comfortably.
                    if tick && n % 40 == 1 {
                        let app = handle.clone();
                        let work = async move { commands::refresh_broker_status(&app).await };
                        if first { work.await } else { broker.start(work) }
                    }

                    let queued = {
                        let mut e = engine.lock().unwrap();
                        if tick {
                            e.tick();
                        }
                        // While the last message is on its way the next ones wait together.
                        if posting.busy() { Vec::new() } else { e.drain_alerts() }
                    };

                    // Push any queued alerts to the webhook (batched, one POST).
                    if !queued.is_empty() {
                        if let Some(url) = webhook.filter(|u| !u.is_empty()) {
                            posting.start(async move {
                                // The Settings page has a test that says why.
                                let _ = alerts::post(&url, &queued.join("\n")).await;
                            });
                        }
                    }

                    // Submit new live orders and poll the ones already out.
                    // Submission returns on the venue's acknowledgement and a
                    // poll is one request per order, so this never stalls the
                    // tick loop the way a blocking wait-for-fill would.
                    // Saved before it is sent, and again with the answer.
                    let save_if_due = || {
                        let due = engine.lock().unwrap().take_save_due();
                        if due {
                            persist::save(&handle);
                        }
                    };
                    save_if_due();
                    execution::cycle(&engine, &creds).await;
                    save_if_due();
                    // Every real fill goes to the append-only tax record.
                    if let Some(path) = commands::fills_file(&handle) {
                        pythia_core::tax::flush(&engine, &path);
                    }

                    // Reconcile against the broker every ~2 minutes — the only
                    // way to notice a fill that landed while we were restarting.
                    if tick && n % 80 == 1 {
                        execution::reconcile(&engine, &creds).await;
                    }
                    // The Alpaca paper account against the demo book: shortly
                    // after startup, then every ten minutes (400 ticks).
                    if tick && n % 400 == 11 {
                        execution::reconcile_demo(&engine, &creds).await;
                    }
                    // A window nobody sees gives its memory back.
                    rest::follow(&handle);
                    // One push a tick, after execution so fills show at once, and
                    // none while the window is in the tray or minimised.
                    if push::window_shown(&handle) {
                        let dto = engine.lock().unwrap().state();
                        sent.emit(&handle, &dto);
                    }

                    // Checkpoint to disk periodically (~every 60s).
                    if tick && n % 40 == 0 {
                        let app = handle.clone();
                        saving.start(async move {
                            let _ = tokio::task::spawn_blocking(move || persist::save(&app)).await;
                        });
                    }
                }
            });

            // Crypto quotes, candles and books with failover across venues
            // (see pythia_core::feeds). The candle interval is read from the
            // preferences before each round, so a changed timeframe applies
            // without a restart.
            let feed_engine = app.state::<AppState>().engine.clone();
            tauri::async_runtime::spawn(pythia_core::feeds::runner::run(
                feed_engine,
                pythia_core::feeds::FeedConfig::from_env(),
                std::sync::Arc::new(|| commands::get_prefs().kraken_interval()),
            ));

            // Model forecasts in shadow mode: scored every hour, never traded.
            let ml = app.state::<pythia_core::ml::SharedMl>().inner().clone();
            tauri::async_runtime::spawn(pythia_core::ml::run(ml));

            // Lab strategies: the research lab's daily target weights, read every
            // five minutes from the synced signals folder, with the forward
            // report's summary for the autopilot's auto pick.
            let lab_handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                let dir = pythia_core::lab::signals_dir();
                if dir.is_none() && pythia_core::labview::data_dir().is_none() {
                    return;
                }
                loop {
                    let (signals, _) = dir.as_deref().map(pythia_core::lab::read_all).unwrap_or_default();
                    let forward = pythia_core::labview::forward_evidence();
                    if let Some(st) = lab_handle.try_state::<AppState>() {
                        let mut e = st.engine.lock().unwrap();
                        for s in signals {
                            e.apply_lab_signal(s);
                        }
                        if let Some(f) = forward {
                            e.apply_lab_forward(f);
                        }
                    }
                    tokio::time::sleep(Duration::from_secs(300)).await;
                }
            });

            // The AI overlay, on its own clock so a slow model call can never
            // delay a tick, a stop check, or an order. Idle and free until the
            // overlay is switched on from the AI Signals page.
            let ai_handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                let mut cursor: usize = 0;
                loop {
                    // Re-read each pass so a changed interval takes effect
                    // without a restart.
                    let secs = commands::get_prefs().ai_interval_sec;
                    tokio::time::sleep(Duration::from_secs(secs)).await;
                    if commands::ai_overlay_pass(&ai_handle, cursor).await {
                        cursor = cursor.wrapping_add(1);
                    }
                }
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_state,
            commands::toggle_kill,
            commands::set_kill,
            commands::set_limits,
            commands::set_strategy_state,
            commands::set_strategy_param,
            commands::add_strategy,
            commands::manual_order,
            commands::flatten,
            commands::set_adaptive_execution,
            commands::autopilot_start,
            commands::autopilot_stop,
            commands::autopilot_pause,
            commands::autopilot_resume,
            commands::autopilot_update,
            commands::save_venue_keys,
            commands::clear_venue_keys,
            commands::venue_status,
            commands::test_alert,
            commands::chart_alert,
            commands::chart_patterns,
            commands::company_filings,
            commands::llm_providers,
            commands::save_llm_key,
            commands::clear_llm_key,
            commands::llm_models,
            commands::save_llm_model,
            commands::save_own_server,
            commands::llm_signal,
            commands::set_live,
            commands::live_verify,
            commands::set_ai_policy,
            commands::alpaca_account,
            commands::live_diagnostics,
            commands::send_test_order,
            stocks::stock_search,
            stocks::stock_add,
            stocks::stock_bars,
            stocks::stock_live,
            world::world_search,
            world::world_bars,
            ticket::ticket_preview,
            ticket::ticket_confirm,
            ticket::ticket_cancel,
            ticket::draft_drop,
            ticket::hand_levels,
            ticket::hand_live,
            ticket::hand_limits,
            ticket::hand_day,
            ticket::hand_stops_here,
            ticket::account_check,
            ticket::ticket_price,
            ticket::auto_create,
            ticket::auto_pause,
            ticket::auto_resume,
            ticket::auto_delete,
            ticket::auto_forecast,
            mcp::mcp_view,
            mcp::mcp_add,
            mcp::mcp_add_web,
            mcp::mcp_sign_in,
            mcp::mcp_sign_in_stop,
            mcp::mcp_sign_out,
            mcp::mcp_remove,
            mcp::mcp_tools,
            mcp::mcp_release,
            mcp::mcp_call,
            mcp::mcp_desk,
            mcp::mcp_desk_set,
            mcp::own_ask,
            mcp::own_stop,
            mcp::roles_ask,
            mcp::roles_stop,
            mcp::roles_price,
            mcp::roles_view,
            mcp::roles_settle,
            mcp::roles_clear,
            commands::research_sweep,
            commands::run_validation,
            commands::exchanges,
            commands::save_exchange_keys,
            commands::clear_exchange_keys,
            commands::wallet_addresses,
            commands::save_wallet_addresses,
            commands::wallet_snapshot,
            commands::ml_status,
            commands::ml_zoo,
            commands::ai_budget,
            commands::set_ai_budget,
            commands::ai_report,
            commands::ml_picks_run,
            commands::tax_export,
            commands::lab_status,
            commands::readiness_settings,
            commands::set_readiness_settings,
            commands::cs2_board,
            commands::pumpfun_live,
            commands::pokemon_status,
            commands::lab_feeds,
            commands::lab_catalog,
            commands::lab_studies,
            commands::tax_save_csv,
            commands::run_ensemble,
            commands::forecast_config,
            commands::set_forecast_config,
            commands::get_prefs,
            commands::save_prefs,
            commands::test_llm_key,
            rest::page_free,
        ])
        .build(tauri::generate_context!())
        .expect("error while running Chartaurus")
        .run(|app, event| {
            // The page closed itself in the tray; the engine goes on without a window.
            if let tauri::RunEvent::ExitRequested { code: None, api, .. } = event {
                if rest::page_closed(app) {
                    api.prevent_exit();
                }
            }
        });
}
