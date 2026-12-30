use std::ffi::c_void;

pub(crate) const KEPT: usize = 32;
pub(crate) const HELD: usize = 8192;

#[repr(C)]
#[derive(Clone, Copy)]
pub(crate) struct Text {
    pub(crate) start: *const u8,
    pub(crate) long: usize,
}

impl Text {
    pub(crate) fn read(&self) -> &str {
        if self.start.is_null() {
            return "";
        }
        unsafe { std::str::from_utf8_unchecked(std::slice::from_raw_parts(self.start, self.long)) }
    }
}

#[repr(C)]
pub(crate) struct Place {
    pub(crate) file: Text,
    pub(crate) func: Text,
    pub(crate) line: usize,
}

pub(crate) type Writer = unsafe extern "C" fn(Text) -> bool;
pub(crate) type Flusher = unsafe extern "C" fn() -> bool;

#[repr(C)]
pub(crate) struct State {
    pub(crate) stack_end: *const c_void,
    pub(crate) thread: usize,
    pub(crate) writer: Option<Writer>,
    pub(crate) flusher: Option<Flusher>,
    pub(crate) is_terminal: bool,
    pub(crate) kind: Text,
    pub(crate) message: Text,
    pub(crate) passed: usize,
    pub(crate) places: [*const Place; KEPT],
    pub(crate) failed: bool,
    pub(crate) used: usize,
    pub(crate) held: [u8; HELD],
}

const _: () = assert!(size_of::<State>() <= 2048 * 8);

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_raise(
    state: &mut State,
    kind: *const u8,
    wide: usize,
    message: *const u8,
    long: usize,
) {
    state.kind = Text { start: kind, long: wide };
    state.message = Text { start: message, long };
    state.passed = 0;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_passed(state: &mut State, place: *const Place) {
    if let Some(slot) = state.places.get_mut(state.passed) {
        *slot = place;
    }
    state.passed += 1;
}
