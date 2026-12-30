use std::cell::Cell;
use std::sync::atomic::AtomicU32;

static mut COUNT: u32 = 0;
static NEXT: AtomicU32 = AtomicU32::new(0);
static NAME: &str = "fixed";

thread_local! {
    static HERE: Cell<u32> = Cell::new(0);
}

fn local() {
    static ONCE: std::sync::OnceLock<u32> = std::sync::OnceLock::new();
}
