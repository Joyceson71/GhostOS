// Compare the kernel's pure IOVA planner against an independent Rust model.
// No privileged operations, physical memory or hardware access.
const PAGE: u64 = 4096;
const CAP: usize = 1024;
const WORDS: usize = CAP / 64;
const SENTINEL: u32 = u32::MAX;

unsafe extern "C" {
    fn fixture_scatter(base: u64, pages: u32, map: *const u64, n: u32, out: *mut u32) -> i32;
    fn fixture_extent(base: u64, pages: u32, map: *const u64, n: u32,
                      align: u32, boundary: u32, out: *mut u32) -> i32;
}

fn valid(base: u64, pages: u32, n: u32) -> bool {
    (1..=CAP as u32).contains(&pages)
        && (1..=pages).contains(&n)
        && base % PAGE == 0
        && base.checked_add(u64::from(pages) * PAGE).is_some()
}

fn map_words(used: &[bool; CAP]) -> [u64; WORDS] {
    let mut words = [0; WORDS];
    for (i, &busy) in used.iter().enumerate() {
        if busy { words[i / 64] |= 1 << (i % 64); }
    }
    words
}

fn compare(base: u64, pages: u32, used: &[bool; CAP], n: u32, align: u32, boundary: u32) {
    let words = map_words(used);
    let want_scatter = if valid(base, pages, n) {
        let free: Vec<u32> = (0..pages).filter(|&i| !used[i as usize]).take(n as usize).collect();
        (free.len() == n as usize).then_some(free)
    } else { None };
    let want_extent = if valid(base, pages, n) && align.is_power_of_two()
        && (boundary == 0 || boundary.is_power_of_two()) {
        used[..pages as usize].windows(n as usize).enumerate().find_map(|(i, run)| {
            let first = base / PAGE + i as u64;
            let last = first + u64::from(n) - 1;
            (first % u64::from(align) == 0
                && (boundary == 0 || first / u64::from(boundary) == last / u64::from(boundary))
                && run.iter().all(|&busy| !busy)).then_some(i as u32)
        })
    } else { None };
    let mut slots = [SENTINEL; CAP];
    let mut start = SENTINEL;
    // SAFETY: map has CAP / 64 words, slots has CAP entries, and start is writable.
    // The C planner validates pages and n before accessing buffers.
    let (scatter, extent) = unsafe {
        (fixture_scatter(base, pages, words.as_ptr(), n, slots.as_mut_ptr()),
         fixture_extent(base, pages, words.as_ptr(), n, align, boundary, &mut start))
    };
    assert_eq!(scatter != 0, want_scatter.is_some());
    if let Some(expected) = want_scatter {
        assert_eq!(&slots[..expected.len()], expected.as_slice());
        assert!(slots[expected.len()..].iter().all(|&x| x == SENTINEL));
    } else {
        assert!(slots.iter().all(|&x| x == SENTINEL));
    }
    assert_eq!(extent != 0, want_extent.is_some());
    assert_eq!(start, want_extent.unwrap_or(SENTINEL));
}

#[test]
fn full_window_and_rejected_requests() {
    let empty = [false; CAP];
    let mut tail = [true; CAP];
    tail[CAP - 1] = false;
    for (base, pages, n, align, boundary) in [
        (0x1000000, 512, 512, 512, 512),
        (0x1000000, 512, 513, 1, 0),
        (0, 0, 1, 1, 0),
        (0x1000000, CAP as u32, CAP as u32, 512, 0),
        (0, CAP as u32 + 1, 1, 1, 0),
        (0, 512, 0, 1, 0),
        (1, 512, 1, 1, 0),
        (u64::MAX - 4095, 1, 1, 1, 0),
        (0, 512, 1, 0, 0),
        (0, 512, 1, 3, 0),
        (0, 512, 1, 1, 3),
    ] {
        compare(base, pages, &empty, n, align, boundary);
    }
    compare(0x1000000, CAP as u32, &tail, 1, 1, 0);
    compare(0x1000000, CAP as u32, &tail, 2, 1, 0);
    let mut cross = [true; CAP];
    cross[510..514].fill(false);
    compare(0x1000000, CAP as u32, &cross, 4, 1, 0);
    compare(0x1000000, CAP as u32, &cross, 4, 1, 512);
    compare(0x1000000, CAP as u32, &cross, 5, 1, 0);
}

fn random(seed: &mut u64) -> u64 {
    *seed ^= *seed << 13;
    *seed ^= *seed >> 7;
    *seed ^= *seed << 17;
    *seed
}

#[test]
fn deterministic_fragmentation() {
    let mut seed = 0x1eaf_512c_2026_1234;
    for case in 0..4096 {
        let pages = 1 + (random(&mut seed) % CAP as u64) as u32;
        let n = 1 + (random(&mut seed) % u64::from(pages + 1)) as u32;
        let base = (0x1000 + random(&mut seed) % 1024) * PAGE;
        let mut used = [false; CAP];
        for busy in &mut used { *busy = random(&mut seed) % 16 < case % 16; }
        let align = 1 << (random(&mut seed) % 10);
        let boundary = if case % 3 == 0 { 0 } else { 1 << (random(&mut seed) % 10) };
        compare(base, pages, &used, n, align, boundary);
    }
}
