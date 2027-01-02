use std::ffi::{CStr, c_char, c_int, c_void};
use std::io::{IsTerminal, Write};

use crate::output::flush;
use crate::state::{KEPT, State};

const NO_READER: c_int = 13;
const ROOM: usize = 256 * 1024;
const FAILED_WRITE: c_int = 120;
const LEAKED: c_int = 99;
const LEAKS: &str = "TYPETHON_LEAKS";

#[cfg(target_os = "macos")]
fn stack() -> (*const c_void, usize) {
    unsafe extern "C" {
        fn pthread_get_stackaddr_np(thread: usize) -> *const c_void;
        fn pthread_get_stacksize_np(thread: usize) -> usize;
    }
    unsafe {
        let thread = thread();
        let size = pthread_get_stacksize_np(thread);
        (pthread_get_stackaddr_np(thread).wrapping_byte_sub(size), size)
    }
}

#[cfg(target_os = "linux")]
fn stack() -> (*const c_void, usize) {
    unsafe extern "C" {
        fn pthread_getattr_np(thread: usize, attr: *mut u64) -> c_int;
        fn pthread_attr_getstack(attr: *const u64, start: *mut *const c_void, size: *mut usize) -> c_int;
        fn pthread_attr_destroy(attr: *mut u64) -> c_int;
    }
    let mut attr = [0_u64; 16];
    let (mut start, mut size) = (std::ptr::null(), 0);
    unsafe {
        if pthread_getattr_np(thread(), attr.as_mut_ptr()) == 0 {
            pthread_attr_getstack(attr.as_ptr(), &raw mut start, &raw mut size);
            pthread_attr_destroy(attr.as_mut_ptr());
        }
    }
    (start, size)
}

fn thread() -> usize {
    unsafe extern "C" {
        fn pthread_self() -> usize;
    }
    unsafe { pthread_self() }
}

pub(crate) fn measure(state: &mut State) {
    let running = thread();
    if state.thread == running {
        return;
    }
    let (end, size) = stack();
    state.thread = running;
    state.stack_end = if end.is_null() { end } else { end.wrapping_byte_add(ROOM.min(size / 2)) };
}

unsafe extern "C" {
    fn signal(number: c_int, how: usize) -> usize;
    fn raise(number: c_int) -> c_int;
}

pub(crate) fn end_by_pipe() {
    unsafe {
        signal(NO_READER, 0);
        raise(NO_READER);
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_start(state: &mut State, count: c_int, args: *const *const c_char) {
    unsafe { signal(NO_READER, 1) };
    measure(state);
    state.given = (count.try_into().unwrap_or(0), args);
    state.is_terminal = std::io::stdout().is_terminal();
}

fn traceback(state: &State) -> String {
    let mut out = String::from("Traceback (most recent call last):\n");
    let kept = state.passed.min(KEPT);
    if state.passed > kept {
        out.push_str(&format!("  [{} calls before these are left out]\n", state.passed - kept));
    }
    for place in state.places[..kept].iter().rev() {
        let place = unsafe { &**place };
        let (file, func) = (place.file.read(), place.func.read());
        out.push_str(&format!("  File \"{file}\", line {}, in {func}\n", place.line));
    }
    let (kind, message) = (state.error.name(), state.error.message());
    let between = if message.is_empty() { "" } else { ": " };
    out.push_str(&format!("{kind}{between}{message}\n"));
    out
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_finish(state: &mut State, raised: bool) -> c_int {
    flush(state);
    let mut code = c_int::from(raised);
    if raised {
        let left = state.error.exit();
        let said = left.as_ref().map_or_else(|| traceback(state), |(_, said)| said.clone());
        let _ = std::io::stderr().write_all(said.as_bytes());
        code = left.map_or(code, |(code, _)| code);
        crate::state::forget(state);
    }
    if state.live != 0 && std::env::var_os(LEAKS).is_some() {
        eprintln!("{} block(s) were never freed", state.live);
        return LEAKED;
    }
    if state.failed && !raised { FAILED_WRITE } else { code }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_chosen(count: c_int, args: *const *const c_char) -> i64 {
    if count < 2 {
        return -1;
    }
    let text = unsafe { CStr::from_ptr(*args.add(1)) };
    text.to_str().ok().and_then(|t| t.parse().ok()).unwrap_or(-1)
}
