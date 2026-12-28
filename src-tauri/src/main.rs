// Prevents an extra console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    // `chartaurus mcp`, started by an AI program: no window, no engine.
    pythia_lib::run_if_asked();
    pythia_lib::run()
}
