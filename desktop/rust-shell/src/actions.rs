//! Bounded asynchronous control execution and result reporting.
use super::*;
static BUSY: AtomicBool = AtomicBool::new(false);
static GENERATION: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static RESULT: Mutex<Option<String>> = Mutex::new(None);
pub fn busy() -> bool {
    BUSY.load(Ordering::Acquire)
}
pub fn generation() -> u64 {
    GENERATION.load(Ordering::Acquire)
}
pub fn result() -> String {
    RESULT
        .lock()
        .ok()
        .and_then(|v| v.clone())
        .unwrap_or_default()
}
fn complete(ok: bool) {
    if let Ok(mut v) = RESULT.lock() {
        *v = Some(
            if ok {
                "Applied"
            } else {
                "Control failed or unavailable"
            }
            .into(),
        );
    }
    GENERATION.fetch_add(1, Ordering::AcqRel);
    BUSY.store(false, Ordering::Release);
}
pub fn submit(argv: Vec<String>) {
    if argv.is_empty()
        || BUSY
            .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
            .is_err()
    {
        return;
    }
    if let Ok(mut v) = RESULT.lock() {
        *v = Some("Applying…".into());
    }
    if thread::Builder::new()
        .spawn(move || {
            let ok = Command::new("timeout")
                .args(["--kill-after=1s", "3s"])
                .args(argv)
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status()
                .is_ok_and(|s| s.success());
            complete(ok);
        })
        .is_err()
    {
        complete(false);
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn completion() {
        let before = generation();
        submit(vec!["false".into()]);
        let end = Instant::now() + Duration::from_secs(4);
        while busy() && Instant::now() < end {
            thread::sleep(Duration::from_millis(10))
        }
        assert!(!busy());
        assert_eq!(generation(), before + 1);
        assert_eq!(result(), "Control failed or unavailable");
    }
}
