use std::ffi::{CStr, c_char, c_int, c_uint, c_ulong, c_void};

use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

const ROOMS: [usize; 17] = [5, 6, 8, 10, 12, 13, 14, 14, 15, 15, 15, 15, 16, 16, 17, 17, 18];
const METHOD: c_int = 8;
const OK: c_int = 0;

#[repr(C)]
struct Stream {
    input: *const u8,
    input_left: c_uint,
    input_total: c_ulong,
    output: *mut u8,
    output_left: c_uint,
    output_total: c_ulong,
    said: *const c_char,
    state: *mut c_void,
    gives: *mut c_void,
    frees: *mut c_void,
    own: *mut c_void,
    kind: c_int,
    sum: c_ulong,
    reserved: c_ulong,
}

unsafe extern "C" {
    fn zlibVersion() -> *const c_char;
    fn deflateInit2_(
        of: *mut Stream,
        level: c_int,
        method: c_int,
        window: c_int,
        memory: c_int,
        strategy: c_int,
        version: *const c_char,
        long: c_int,
    ) -> c_int;
    fn deflate(of: *mut Stream, flush: c_int) -> c_int;
    fn deflateEnd(of: *mut Stream) -> c_int;
    fn deflateCopy(into: *mut Stream, of: *mut Stream) -> c_int;
    fn deflateSetDictionary(of: *mut Stream, start: *const u8, long: c_uint) -> c_int;
    fn inflateInit2_(of: *mut Stream, window: c_int, version: *const c_char, long: c_int) -> c_int;
    fn inflate(of: *mut Stream, flush: c_int) -> c_int;
    fn inflateEnd(of: *mut Stream) -> c_int;
    fn inflateCopy(into: *mut Stream, of: *mut Stream) -> c_int;
    fn inflateSetDictionary(of: *mut Stream, start: *const u8, long: c_uint) -> c_int;
    fn crc32(before: c_ulong, start: *const u8, long: c_uint) -> c_ulong;
    fn adler32(before: c_ulong, start: *const u8, long: c_uint) -> c_ulong;
}

struct Flow {
    stream: Stream,
    packs: bool,
    status: c_int,
    left: usize,
}

fn small(number: i64) -> c_int {
    c_int::try_from(number).unwrap_or(c_int::MAX)
}

impl Flow {
    fn new(packs: bool) -> Box<Self> {
        Box::new(Self { stream: unsafe { std::mem::zeroed() }, packs, status: OK, left: 0 })
    }

    fn step(&mut self, data: &[u8], flush: c_int, most: usize) -> Vec<u8> {
        let mut made: Vec<u8> = Vec::new();
        let mut rest = data;
        self.status = OK;
        let mut rooms = ROOMS.into_iter().map(|power| 1024 << power);
        loop {
            let part = &rest[..rest.len().min(1 << 30)];
            let flush = if part.len() < rest.len() { 0 } else { flush };
            let before = made.len();
            let room = (most - before).min(rooms.next().unwrap_or(1 << 28));
            made.reserve(room);
            self.stream.input = part.as_ptr();
            self.stream.input_left = c_uint::try_from(part.len()).unwrap_or(0);
            self.stream.output_left = c_uint::try_from(room).unwrap_or(0);
            unsafe {
                self.stream.output = made.as_mut_ptr().add(before);
                let of = &raw mut self.stream;
                self.status = if self.packs { deflate(of, flush) } else { inflate(of, flush) };
                let unused = usize::try_from(self.stream.output_left).unwrap_or(0);
                made.set_len(before + room - unused);
            }
            let left = usize::try_from(self.stream.input_left).unwrap_or(0);
            rest = &rest[part.len() - left..];
            let is_full = self.stream.output_left == 0;
            let goes_on = self.status == OK && (is_full || !rest.is_empty()) && made.len() < most;
            if !goes_on {
                break;
            }
        }
        self.left = rest.len();
        made
    }

    fn end(&mut self) {
        unsafe {
            if self.packs {
                deflateEnd(&raw mut self.stream)
            } else {
                inflateEnd(&raw mut self.stream)
            };
        }
    }
}

fn at<'f>(of: i64) -> &'f mut Flow {
    unsafe { &mut *std::ptr::with_exposed_provenance_mut(size(of)) }
}

fn kept(flow: Box<Flow>) -> i64 {
    signed(Box::into_raw(flow).expose_provenance())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_flow_start(_: &State, packs: bool, plan: *mut i64) -> i64 {
    let mut flow = Flow::new(packs);
    let long = small(signed(size_of::<Stream>()));
    unsafe {
        let [level, window, memory, strategy] = [0, 1, 2, 3].map(|part| small(*plan.add(part)));
        let of = &raw mut flow.stream;
        let status = if packs {
            deflateInit2_(of, level, METHOD, window, memory, strategy, zlibVersion(), long)
        } else {
            inflateInit2_(of, window, zlibVersion(), long)
        };
        *plan.add(4) = i64::from(status);
        if status == OK { kept(flow) } else { 0 }
    }
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_words(_: &State, of: i64, words: Text) -> i64 {
    let flow = at(of);
    let (data, packs) = (words.bytes(), flow.packs);
    let long = c_uint::try_from(data.len()).unwrap_or(c_uint::MAX);
    let set = if packs { deflateSetDictionary } else { inflateSetDictionary };
    i64::from(unsafe { set(&raw mut flow.stream, data.as_ptr(), long) })
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_step(state: &mut State, of: i64, data: Text, flush: i64, most: i64) -> Str {
    let most = if most < 0 { usize::MAX } else { size(most) };
    Str::held(state, &at(of).step(data.bytes(), small(flush), most))
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_status(_: &State, of: i64) -> i64 {
    i64::from(at(of).status)
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_left(_: &State, of: i64) -> i64 {
    signed(at(of).left)
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_said(state: &mut State, of: i64) -> Str {
    let said = at(of).stream.said;
    let text = if said.is_null() { c"" } else { unsafe { CStr::from_ptr(said) } };
    Str::new(state, &text.to_string_lossy())
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_twin(_: &State, of: i64) -> i64 {
    let flow = at(of);
    let mut twin = Flow::new(flow.packs);
    let copy = if flow.packs { deflateCopy } else { inflateCopy };
    twin.status = flow.status;
    let status = unsafe { copy(&raw mut twin.stream, &raw mut flow.stream) };
    if status == OK { kept(twin) } else { 0 }
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_end(_: &State, of: i64) -> bool {
    at(of).end();
    drop(unsafe { Box::from_raw(at(of)) });
    false
}

#[unsafe(no_mangle)]
extern "C" fn tt_flow_version(state: &mut State) -> Str {
    let text = unsafe { CStr::from_ptr(zlibVersion()) };
    Str::new(state, &text.to_string_lossy())
}

fn summed(sum: unsafe extern "C" fn(c_ulong, *const u8, c_uint) -> c_ulong, data: Text, before: i64) -> i64 {
    let start = c_ulong::try_from(before).unwrap_or(0);
    let parts = data.bytes().chunks(1 << 30);
    let whole = parts.fold(start, |total, part| unsafe {
        sum(total, part.as_ptr(), c_uint::try_from(part.len()).unwrap_or(0))
    });
    i64::try_from(whole).unwrap_or(0)
}

#[unsafe(no_mangle)]
extern "C" fn tt_sum_crc32(_: &State, data: Text, before: i64) -> i64 {
    summed(crc32, data, before)
}

#[unsafe(no_mangle)]
extern "C" fn tt_sum_adler32(_: &State, data: Text, before: i64) -> i64 {
    summed(adler32, data, before)
}
