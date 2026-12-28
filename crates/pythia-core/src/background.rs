//! Work beside a host's tick loop: a slow answer from the network must not
//! hold up stops and orders.

use std::future::Future;
use tokio::task::JoinHandle;

/// One kind of work, never twice at the same time.
#[derive(Default)]
pub struct Background(Option<JoinHandle<()>>);

impl Background {
    pub fn busy(&self) -> bool {
        self.0.as_ref().is_some_and(|t| !t.is_finished())
    }

    /// Run `work` on its own, unless the last round of it is still going.
    pub fn start(&mut self, work: impl Future<Output = ()> + Send + 'static) {
        if !self.busy() {
            self.0 = Some(tokio::spawn(work));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicU32, Ordering::SeqCst};
    use std::sync::Arc;
    use std::time::Duration;

    #[tokio::test]
    async fn a_slow_round_holds_nothing_up_and_is_not_started_twice() {
        let ran = Arc::new(AtomicU32::new(0));
        let slow = || {
            let ran = ran.clone();
            async move {
                ran.fetch_add(1, SeqCst);
                tokio::time::sleep(Duration::from_millis(80)).await;
            }
        };
        let mut b = Background::default();
        let t = std::time::Instant::now();
        b.start(slow());
        b.start(slow());
        assert!(t.elapsed() < Duration::from_millis(40), "the caller goes on");
        tokio::time::sleep(Duration::from_millis(200)).await;
        assert_eq!(ran.load(SeqCst), 1);
        assert!(!b.busy());
        b.start(slow());
        tokio::time::sleep(Duration::from_millis(20)).await;
        assert_eq!(ran.load(SeqCst), 2);
    }
}
