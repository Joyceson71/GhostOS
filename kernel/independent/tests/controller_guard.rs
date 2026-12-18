// Host-only concurrency test. Link with controller_guard_fixture.c.
use std::thread;

unsafe extern "C" {
    fn submit_fixture(index: u32);
    fn verify_fixture(index: u32, count: u32) -> i32;
}

#[test]
fn concurrent_ring_wrap() {
    const N: u32 = 20_000;
    thread::scope(|scope| {
        for worker in 0..8 {
            scope.spawn(move || {
                for _ in 0..N {
                    // SAFETY: both fixture indices are valid and submissions lock each ring.
                    unsafe { submit_fixture(u32::from(worker >= 5)) };
                }
            });
        }
    });
    // SAFETY: all workers joined before inspection.
    unsafe {
        assert_eq!(verify_fixture(0, 5 * N), 1);
        assert_eq!(verify_fixture(1, 3 * N), 1);
    }
}
