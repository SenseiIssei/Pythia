//! `GET /api/stream`: the state over a WebSocket, at once and then with every
//! tick. With `?changes=1` a push after the first carries only the parts that
//! changed (`pythia_core::push`); without it each one is whole, as before.

use super::*;
use axum::extract::Query;
use pythia_core::push::Changes;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
use tokio::sync::broadcast;

/// One push, in the forms somebody listens for.
#[derive(Clone)]
struct Frame {
    whole: Option<Arc<str>>,
    changes: Option<Arc<str>>,
}

/// Everybody who listens, to the whole state or to its changes.
#[derive(Clone)]
pub(crate) struct Listeners(Arc<Inner>);

struct Inner {
    tx: broadcast::Sender<Frame>,
    open: [AtomicUsize; 2],
    /// What the last push to the second kind carried. Locked until that push
    /// is out, so that nobody joins in the middle of one.
    sent: Mutex<Changes>,
}

impl Default for Listeners {
    fn default() -> Self {
        Listeners(Arc::new(Inner { tx: broadcast::channel(4).0, open: Default::default(), sent: Default::default() }))
    }
}

struct Counted(Listeners, usize);

impl Drop for Counted {
    fn drop(&mut self) {
        self.0 .0.open[self.1].fetch_sub(1, Relaxed);
    }
}

impl Listeners {
    fn count(&self, changes: bool) -> Counted {
        self.0.open[changes as usize].fetch_add(1, Relaxed);
        Counted(self.clone(), changes as usize)
    }

    /// From here on every push. The first one of changes is whole, since the
    /// state a listener starts with lies between two pushes.
    fn join(&self, changes: bool) -> broadcast::Receiver<Frame> {
        let mut sent = self.0.sent.lock().unwrap();
        if changes {
            *sent = Changes::default();
        }
        self.0.tx.subscribe()
    }

    /// Send the state to everybody listening. With nobody there it is neither
    /// built nor written out.
    pub(crate) fn push(&self, engine: &Mutex<Engine>) {
        if self.0.open.iter().any(|n| n.load(Relaxed) > 0) {
            // Written out after the engine is free again.
            let state = engine.lock().unwrap().state();
            self.send(&state);
        }
    }

    /// The same with a state already there.
    pub(crate) fn send(&self, state: &EngineState) {
        let [whole, changes] = [0, 1].map(|i| self.0.open[i].load(Relaxed) > 0);
        if !whole && !changes {
            return;
        }
        let mut sent = self.0.sent.lock().unwrap();
        let _ = self.0.tx.send(Frame {
            whole: whole.then(|| serde_json::to_string(state).unwrap_or_default().into()),
            changes: changes.then(|| sent.json(state).into()),
        });
    }
}

#[derive(Deserialize)]
pub(crate) struct Want {
    #[serde(default)]
    changes: u8,
}

pub(crate) async fn open(ws: WebSocketUpgrade, State(st): State<AppState>, Query(want): Query<Want>) -> impl IntoResponse {
    ws.on_upgrade(move |socket| listen(socket, st, want.changes == 1))
}

async fn listen(mut socket: WebSocket, st: AppState, changes: bool) {
    let _counted = st.tx.count(changes);
    loop {
        // The whole state: right away, so that the page need not wait for a
        // tick, and again when it could not keep up.
        let mut rx = st.tx.join(changes);
        let now = st.engine.lock().unwrap().state();
        let now = serde_json::to_string(&now).unwrap_or_default();
        if socket.send(Message::Text(now)).await.is_err() {
            return;
        }
        loop {
            tokio::select! {
                msg = rx.recv() => match msg {
                    Ok(f) => {
                        let Some(text) = (if changes { f.changes } else { f.whole }) else { continue };
                        if socket.send(Message::Text(text.to_string())).await.is_err() {
                            return; // client gone
                        }
                    }
                    Err(broadcast::error::RecvError::Lagged(_)) => break,
                    Err(broadcast::error::RecvError::Closed) => return,
                },
                // Drain inbound frames so pings/closes are handled; ignore contents.
                inbound = socket.recv() => match inbound {
                    Some(Ok(_)) => {}
                    _ => return,
                },
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    fn json(s: Option<Arc<str>>) -> Value {
        serde_json::from_str(&s.expect("somebody listens for it")).unwrap()
    }

    #[test]
    fn only_who_asked_for_changes_gets_them_and_starts_with_a_whole_state() {
        let engine = Mutex::new(Engine::new());
        engine.lock().unwrap().tick();
        let all = Listeners::default();
        let (_a, mut old) = (all.count(false), all.join(false));
        all.push(&engine);
        let f = old.try_recv().unwrap();
        assert!(f.changes.is_none(), "nobody asked for changes");
        assert!(json(f.whole).get("journal").is_some());

        let (_b, mut new) = (all.count(true), all.join(true));
        all.push(&engine);
        assert!(json(new.try_recv().unwrap().changes).get("unchanged").is_none(), "the first one is whole");
        all.push(&engine);
        let f = new.try_recv().unwrap();
        assert!(json(f.changes.clone()).get("journal").is_none(), "the same journal is not sent again");
        assert!(f.changes.unwrap().len() * 3 < f.whole.clone().unwrap().len());
        assert!(json(f.whole).get("journal").is_some(), "the others go on as before");

        // A second page opens: the next push is whole again.
        let (_c, mut third) = (all.count(true), all.join(true));
        all.push(&engine);
        assert!(json(third.try_recv().unwrap().changes).get("unchanged").is_none());
    }

    #[test]
    fn with_nobody_listening_the_state_is_not_built() {
        let engine = Mutex::new(Engine::new());
        let all = Listeners::default();
        drop(all.count(true));
        // It would wait for this lock.
        let _held = engine.lock().unwrap();
        all.push(&engine);
    }
}
