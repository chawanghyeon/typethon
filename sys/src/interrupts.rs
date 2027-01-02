use std::ffi::{c_int, c_void};
use std::io::{Error, ErrorKind};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use crate::output::flush;
use crate::state::State;

const INTERRUPT: c_int = 2;
const MARK: u64 = 0x7479_7065_7468_6f6e;
const ROOM: usize = 64 * 1024 / size_of::<u128>();

#[cfg(target_os = "macos")]
const ON_STACK: c_int = 1;
#[cfg(target_os = "linux")]
const ON_STACK: c_int = 0x0800_0000;

const SET_MASK: c_int = if cfg!(target_os = "macos") { 3 } else { 2 };

#[repr(C)]
#[cfg(target_os = "macos")]
struct Stack {
    start: *mut c_void,
    size: usize,
    flags: c_int,
}

#[repr(C)]
#[cfg(target_os = "linux")]
struct Stack {
    start: *mut c_void,
    flags: c_int,
    size: usize,
}

#[repr(C)]
#[cfg(target_os = "macos")]
struct Action {
    handler: usize,
    mask: u32,
    flags: c_int,
}

#[repr(C)]
#[cfg(target_os = "linux")]
struct Action {
    handler: usize,
    mask: [u64; 16],
    flags: c_int,
    restorer: usize,
}

#[repr(C, align(16))]
pub(crate) struct Ears {
    mark: u64,
    told: *const AtomicBool,
    held: AtomicBool,
    room: [u128; ROOM],
}

unsafe extern "C" {
    fn signal(number: c_int, how: usize) -> usize;
    fn raise(number: c_int) -> c_int;
    fn sigaction(number: c_int, new: *const Action, old: *mut Action) -> c_int;
    fn pthread_sigmask(how: c_int, new: *const [u64; 16], old: *mut [u64; 16]) -> c_int;
    fn sigaltstack(new: *const Stack, old: *mut Stack) -> c_int;
}

pub(crate) fn unheard<T>(work: impl FnOnce() -> T) -> T {
    let (all, mut before) = ([u64::MAX; 16], [0; 16]);
    unsafe { pthread_sigmask(SET_MASK, &raw const all, &raw mut before) };
    let made = work();
    unsafe { pthread_sigmask(SET_MASK, &raw const before, std::ptr::null_mut()) };
    made
}

impl Ears {
    fn told(&self) -> &AtomicBool {
        unsafe { &*self.told }
    }

    fn taken(&self) -> bool {
        self.told().swap(false, Ordering::SeqCst)
    }
}

fn ears<'a>() -> Option<&'a Ears> {
    let mut stack = Stack { start: std::ptr::null_mut(), flags: 0, size: 0 };
    unsafe {
        if sigaltstack(std::ptr::null(), &raw mut stack) != 0 || stack.size != size_of::<Ears>() {
            return None;
        }
        stack.start.cast::<Ears>().as_ref().filter(|found| found.mark == MARK)
    }
}

pub(crate) fn end_by_interrupt() {
    unsafe {
        signal(INTERRUPT, 0);
        raise(INTERRUPT);
    }
}

extern "C" fn hear(_number: c_int) {
    if ears().is_none_or(|found| found.told().swap(true, Ordering::SeqCst)) {
        end_by_interrupt();
    }
}

pub(crate) fn is_told() -> bool {
    ears().is_some_and(|found| found.told().load(Ordering::SeqCst) && !found.held.load(Ordering::SeqCst))
}

pub(crate) fn stops(error: &Error) -> bool {
    error.kind() != ErrorKind::Interrupted || is_told()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_interrupts_heard(state: &mut State) -> bool {
    if state.ears.is_null() {
        listen(state);
    }
    false
}

fn listen(state: &mut State) {
    let layout = std::alloc::Layout::new::<Ears>();
    let made = unsafe { std::alloc::alloc_zeroed(layout) }.cast::<Ears>();
    if made.is_null() {
        return;
    }
    state.ears = made;
    let stack = Stack { start: made.cast(), flags: 0, size: size_of::<Ears>() };
    unsafe {
        (&raw mut (*made).mark).write(MARK);
        (&raw mut (*made).told).write(&raw const state.is_told);
        let mut action: Action = std::mem::zeroed();
        sigaction(INTERRUPT, std::ptr::null(), &raw mut action);
        if action.handler == 0 && sigaltstack(&raw const stack, std::ptr::null_mut()) == 0 {
            action.handler = hear as *const () as usize;
            action.flags = ON_STACK;
            sigaction(INTERRUPT, &raw const action, std::ptr::null_mut());
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_interrupt_told(state: &mut State) -> bool {
    unsafe { state.ears.as_ref() }.is_some_and(|found| !found.held.load(Ordering::SeqCst) && found.taken())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_interrupt_taken(state: &mut State) -> bool {
    unsafe { state.ears.as_ref() }.is_some_and(Ears::taken)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_interrupt_held(state: &mut State, is_held: bool) -> bool {
    if let Some(found) = unsafe { state.ears.as_ref() } {
        found.held.store(is_held, Ordering::SeqCst);
    }
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_pause(state: &mut State, seconds: f64) -> bool {
    flush(state);
    let whole = Duration::try_from_secs_f64(seconds).unwrap_or(Duration::ZERO);
    let mut left = [whole.as_secs().cast_signed(), i64::from(whole.subsec_nanos())];
    unsafe extern "C" {
        fn nanosleep(asked: *const i64, left: *mut i64) -> c_int;
    }
    while unsafe { nanosleep(left.as_ptr(), left.as_mut_ptr()) } != 0 {
        if ears().is_some_and(|found| found.told().load(Ordering::SeqCst)) || !is_cut() {
            break;
        }
    }
    false
}

fn is_cut() -> bool {
    Error::last_os_error().kind() == ErrorKind::Interrupted
}
