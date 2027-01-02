use crate::copy::copy;
use crate::deep::Waiting;
use crate::heap::Heap;
use std::ffi::{c_int, c_void};
use std::mem::MaybeUninit;
use std::sync::atomic::AtomicBool;

pub(crate) const KEPT: usize = 32;
pub(crate) const HELD: usize = 8192;
pub(crate) const HEADER: usize = 16;

#[repr(C)]
#[derive(Clone, Copy)]
pub(crate) struct Text {
    pub(crate) start: *const u8,
    pub(crate) long: usize,
}

impl Text {
    pub(crate) fn bytes<'t>(self) -> &'t [u8] {
        if self.start.is_null() {
            return &[];
        }
        unsafe { std::slice::from_raw_parts(self.start, self.long) }
    }

    pub(crate) fn letters(self) -> usize {
        if self.start.is_null() {
            return 0;
        }
        unsafe { *self.start.wrapping_byte_sub(8).cast::<usize>() }
    }

    pub(crate) fn is_ascii(self) -> bool {
        self.letters() == self.long
    }

    pub(crate) fn read<'t>(self) -> &'t str {
        unsafe { std::str::from_utf8_unchecked(self.bytes()) }
    }
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(crate) struct One {
    count: i64,
    letters: i64,
    bytes: [u8; 8],
}

#[unsafe(no_mangle)]
pub(crate) static tt_letters: [One; 128] = {
    let mut all = [One { count: -1, letters: 1, bytes: [0; 8] }; 128];
    let mut at = 0_u8;
    while at < 128 {
        all[at as usize].bytes[0] = at;
        at += 1;
    }
    all
};

#[repr(C)]
#[derive(Clone, Copy)]
pub(crate) struct Str {
    pub(crate) block: *mut i64,
    pub(crate) long: usize,
}

impl Str {
    pub(crate) fn new(state: &mut State, text: &str) -> Self {
        Self::made(state, text.as_bytes(), text.chars().count())
    }

    pub(crate) fn held(state: &mut State, bytes: &[u8]) -> Self {
        Self::made(state, bytes, bytes.len())
    }

    pub(crate) fn made(state: &mut State, text: &[u8], letters: usize) -> Self {
        if let ([only], 1) = (text, letters)
            && let Some(one) = tt_letters.get(usize::from(*only))
        {
            return Self { block: std::ptr::from_ref(one).cast_mut().cast(), long: 1 };
        }
        unsafe {
            let block = tt_alloc(state, HEADER + text.len()).cast::<i64>();
            *block = 1;
            *block.add(1) = i64::try_from(letters).unwrap_or(0);
            copy(block.byte_add(HEADER).cast(), text);
            Self { block, long: text.len() }
        }
    }

    pub(crate) fn filled(
        state: &mut State,
        long: usize,
        letters: usize,
        fill: impl FnOnce(&mut [MaybeUninit<u8>]),
    ) -> Self {
        unsafe {
            let block = tt_alloc(state, HEADER + long).cast::<i64>();
            *block = 1;
            *block.add(1) = i64::try_from(letters).unwrap_or(0);
            let start = block.byte_add(HEADER).cast();
            fill(std::slice::from_raw_parts_mut(start, long));
            Self { block, long }
        }
    }

    pub(crate) fn text(&self) -> Text {
        Text { start: self.block.wrapping_byte_add(HEADER).cast(), long: self.long }
    }

    pub(crate) fn drop(self, state: &mut State) {
        unsafe {
            if *self.block == 1 {
                tt_free(state, self.block.cast());
            } else if *self.block > 1 {
                *self.block -= 1;
            }
        }
    }
}

#[repr(C)]
pub(crate) struct Info {
    base: *const Self,
    name: Text,
    size: usize,
    shows: *const c_void,
    drops: unsafe extern "C" fn(*mut c_void),
}

#[repr(C)]
struct Head {
    text: Str,
    quoted: [i64; 3],
    holders: i64,
    exit: i64,
    origin: *mut c_void,
    origin_name: Str,
    trace: Str,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(crate) struct Boxed {
    info: *const Info,
    data: *mut c_void,
}

impl Boxed {
    pub(crate) const NONE: Self = Self { info: std::ptr::null(), data: std::ptr::null_mut() };

    pub(crate) fn name(&self) -> &str {
        if self.info.is_null() { "" } else { unsafe { (*self.info).name.read() } }
    }

    pub(crate) fn base(&self) -> Self {
        if self.info.is_null() { *self } else { Self { info: unsafe { (*self.info).base }, ..*self } }
    }

    pub(crate) fn is_none(&self) -> bool {
        self.info.is_null()
    }

    pub(crate) fn exit(&self) -> Option<(c_int, String)> {
        if self.data.is_null() {
            return None;
        }
        match unsafe { (*self.data.cast::<Head>()).exit } {
            0 => None,
            1 => Some((1, format!("{}\n", self.message()))),
            code => Some((c_int::try_from(code - 2).unwrap_or(1), String::new())),
        }
    }

    pub(crate) fn origin(&self) -> *mut c_void {
        if self.data.is_null() { std::ptr::null_mut() } else { unsafe { (*self.data.cast::<Head>()).origin } }
    }

    pub(crate) fn trace(&mut self) -> Option<&mut Str> {
        (!self.data.is_null()).then(|| unsafe { &mut (*self.data.cast::<Head>()).trace })
    }

    pub(crate) fn message(&self) -> &str {
        if self.data.is_null() {
            return "";
        }
        unsafe { (*self.data.cast::<Head>()).text.text().read() }
    }

    pub(crate) fn drop(self, state: &mut State) {
        if !self.info.is_null() {
            unsafe {
                let holders = &raw mut (*self.data.cast::<Head>()).holders;
                if *holders > 0 {
                    *holders -= 1;
                    return;
                }
                ((*self.info).drops)(self.data);
                tt_free(state, self.data);
            }
        }
    }
}

#[repr(C)]
pub(crate) struct Place {
    pub(crate) file: Text,
    pub(crate) func: Text,
    pub(crate) line: usize,
}

pub(crate) type Writer = unsafe extern "C" fn(*mut State, Text) -> bool;
pub(crate) type Reader = unsafe extern "C" fn(*mut State) -> bool;
pub(crate) type Flusher = unsafe extern "C" fn() -> bool;
pub(crate) type Releaser = unsafe extern "C" fn(*mut State, *mut c_void);

#[repr(C)]
pub(crate) struct State {
    pub(crate) stack_end: *const c_void,
    pub(crate) error: Boxed,
    pub(crate) waiting: Waiting,
    pub(crate) live: i64,
    pub(crate) heap: Heap,
    pub(crate) is_told: AtomicBool,
    pub(crate) ears: *mut crate::interrupts::Ears,
    pub(crate) thread: usize,
    pub(crate) writer: Option<Writer>,
    pub(crate) flusher: Option<Flusher>,
    pub(crate) releaser: Option<Releaser>,
    pub(crate) teller: Option<Writer>,
    pub(crate) reader: Option<Reader>,
    pub(crate) args: Option<fn() -> Vec<String>>,
    pub(crate) given: (usize, *const *const std::ffi::c_char),
    pub(crate) ahead: *mut crate::streams::Ahead,
    pub(crate) sinks: *mut crate::sinks::Sinks,
    pub(crate) module: *mut c_void,
    pub(crate) loads: bool,
    pub(crate) homes: [*mut c_void; 2],
    pub(crate) outside: [Option<crate::module::Call>; 8],
    pub(crate) frame_class: *mut c_void,
    pub(crate) wait_class: *mut c_void,
    pub(crate) turn: *mut c_void,
    pub(crate) thrown: *mut c_void,
    pub(crate) classes: *mut Vec<crate::objects::Class>,
    pub(crate) raised: *mut Vec<usize>,
    pub(crate) ending: *mut Vec<*mut c_void>,
    pub(crate) is_interrupted: bool,
    pub(crate) is_terminal: bool,
    pub(crate) keeps_traces: bool,
    pub(crate) passed: usize,
    pub(crate) places: [*const Place; KEPT],
    pub(crate) failed: bool,
    pub(crate) used: usize,
    pub(crate) held: [u8; HELD],
}

const _: () = assert!(size_of::<State>() <= 2048 * 8);
const _: () = assert!(std::mem::offset_of!(State, error) == 8 && std::mem::offset_of!(State, waiting) == 24);
const _: () = assert!(std::mem::offset_of!(State, live) == 40 && std::mem::offset_of!(State, heap) == 48);
const _: () = assert!(std::mem::offset_of!(State, is_told) == 1648);

#[unsafe(no_mangle)]
pub(crate) unsafe extern "C" fn tt_alloc(state: &mut State, size: usize) -> *mut c_void {
    let made = state.heap.take(size);
    if made.is_null() {
        out_of_memory();
    }
    state.live += 1;
    made
}

pub(crate) fn out_of_memory() -> ! {
    eprintln!("MemoryError");
    std::process::abort();
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_alloc_many(state: &mut State, count: usize, size: usize) -> *mut c_void {
    unsafe { tt_alloc(state, whole(count, size)) }
}

fn whole(count: usize, size: usize) -> usize {
    let most = usize::try_from(isize::MAX).unwrap_or(0);
    count.checked_mul(size).filter(|size| *size <= most).unwrap_or(most)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_grown(
    state: &mut State,
    place: *mut c_void,
    count: usize,
    size: usize,
) -> *mut c_void {
    let size = whole(count, size);
    if place.is_null() {
        return unsafe { tt_alloc(state, size) };
    }
    let made = state.heap.grown(place, size);
    if made.is_null() {
        out_of_memory();
    }
    made
}

#[unsafe(no_mangle)]
pub(crate) unsafe extern "C" fn tt_free(state: &mut State, place: *mut c_void) {
    if !place.is_null() {
        state.live -= 1;
        state.heap.give(place);
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_raise(state: &mut State, error: &Boxed, is_new: i64) {
    let error = *error;
    forget(state);
    state.error = error;
    if is_new != 0 {
        state.passed = 0;
    } else if state.keeps_traces {
        crate::traces::restore(state);
    }
}

pub(crate) fn forget(state: &mut State) {
    let error = std::mem::replace(&mut state.error, Boxed::NONE);
    error.drop(state);
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_take(state: &mut State, into: &mut Boxed) {
    if state.keeps_traces {
        crate::traces::keep(state);
    }
    *into = std::mem::replace(&mut state.error, Boxed::NONE);
}

#[repr(C)]
pub(crate) struct Aside {
    error: Boxed,
    passed: usize,
    places: [*const Place; KEPT],
}

const _: () = assert!(size_of::<Aside>() <= 40 * 8);

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_set_aside(state: &mut State, into: &mut Aside) {
    into.error = std::mem::replace(&mut state.error, Boxed::NONE);
    into.passed = state.passed;
    into.places = state.places;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_put_back(state: &mut State, from: &Aside) {
    forget(state);
    state.error = from.error;
    state.passed = from.passed;
    state.places = from.places;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_passed(state: &mut State, place: *const Place) {
    if let Some(slot) = state.places.get_mut(state.passed) {
        *slot = place;
    }
    state.passed += 1;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_origin_end(state: *mut State, origin: *mut c_void) -> i64 {
    if let Some(releaser) = unsafe { (*state).releaser } {
        unsafe { releaser(state, origin) };
    }
    0
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_place_file(state: &mut State, place: *const Place) -> Str {
    let file = unsafe { place.as_ref() }.map_or("", |place| place.file.read());
    Str::new(state, file)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_place_line(_state: &mut State, place: *const Place) -> i64 {
    unsafe { place.as_ref() }.map_or(0, |place| i64::try_from(place.line).unwrap_or(0))
}
