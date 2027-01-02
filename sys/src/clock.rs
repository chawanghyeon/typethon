use std::ffi::{CStr, CString, c_char, c_int, c_long};
use std::hash::{BuildHasher, Hasher, RandomState};
use std::time::Duration;

use crate::output::flush;
use crate::state::{State, Str, Text};

const MONOTONIC: c_int = if cfg!(target_os = "macos") { 6 } else { 1 };
const OF_PROCESS: c_int = if cfg!(target_os = "macos") { 12 } else { 2 };
const LARGEST: usize = 1 << 24;

#[repr(C)]
#[derive(Clone, Copy)]
struct Broken {
    fields: [c_int; 9],
    offset: c_long,
    zone: *const c_char,
}

const BLANK: Broken = Broken { fields: [0; 9], offset: 0, zone: std::ptr::null() };

unsafe extern "C" {
    fn clock_gettime(clock: c_int, into: *mut [c_long; 2]) -> c_int;
    fn gmtime_r(at: *const c_long, into: *mut Broken) -> *mut Broken;
    fn localtime_r(at: *const c_long, into: *mut Broken) -> *mut Broken;
    fn mktime(given: *mut Broken) -> c_long;
    fn strftime(into: *mut c_char, most: usize, format: *const c_char, given: *const Broken) -> usize;
    fn tzset();
}

fn put(into: *mut i64, parts: &[i64]) {
    parts.iter().enumerate().for_each(|(at, part)| unsafe { into.add(at).write(*part) });
}

fn given(fields: *const i64) -> Option<Broken> {
    let mut made = BLANK;
    for (at, slot) in [5, 4, 3, 2, 1, 0, 6, 7, 8].into_iter().zip(&mut made.fields) {
        let field = unsafe { fields.add(at).read() };
        let shift = match at {
            0 => -1900,
            1 | 7 => -1,
            6 => 1,
            _ => 0,
        };
        *slot = c_int::try_from(field.checked_add(shift)?).ok()?;
    }
    made.fields[6] = made.fields[6].rem_euclid(7);
    made.offset = unsafe { fields.add(9).read() };
    Some(made)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_clock_ticks(_state: &mut State, which: i64) -> i64 {
    let mut now = [0; 2];
    let clock = match which {
        0 => 0,
        1 => MONOTONIC,
        _ => OF_PROCESS,
    };
    unsafe { clock_gettime(clock, &raw mut now) };
    now[0].saturating_mul(1_000_000_000).saturating_add(now[1])
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_clock_break(state: &mut State, secs: i64, is_local: bool, into: *mut i64) -> Str {
    let mut made = BLANK;
    let break_up = if is_local { localtime_r } else { gmtime_r };
    let is_wrong = unsafe { break_up(&raw const secs, &raw mut made) }.is_null();
    let [sec, min, hour, mday, mon, year, wday, yday, isdst] = made.fields.map(i64::from);
    let parts = [year + 1900, mon + 1, mday, hour, min, sec, (wday + 6) % 7, yday + 1, isdst];
    put(into, &parts);
    unsafe { put(into.add(9), &[made.offset, i64::from(is_wrong)]) };
    let zone = if made.zone.is_null() { c"" } else { unsafe { CStr::from_ptr(made.zone) } };
    Str::new(state, &zone.to_string_lossy())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_clock_join(_state: &mut State, fields: *mut i64) -> i64 {
    let made = given(fields).and_then(|mut made| {
        made.fields[6] = -1;
        let secs = unsafe { mktime(&raw mut made) };
        (secs != -1 || made.fields[6] != -1).then_some(secs)
    });
    unsafe { fields.add(10).write(i64::from(made.is_none())) };
    made.unwrap_or(0)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_clock_format(state: &mut State, format: Text, fields: *const i64, zone: Text) -> Str {
    let (format, zone) = (CString::new(format.bytes()), CString::new(zone.bytes()));
    let (Ok(format), Ok(zone), Some(mut made)) = (format, zone, given(fields)) else {
        return Str::new(state, "");
    };
    made.zone = zone.as_ptr();
    let mut room = 1024;
    loop {
        let mut into = vec![0_u8; room];
        let long = unsafe { strftime(into.as_mut_ptr().cast(), room, format.as_ptr(), &raw const made) };
        if long > 0 || room >= LARGEST || room > 256 * format.as_bytes().len() {
            return Str::new(state, &String::from_utf8_lossy(&into[..long]));
        }
        room *= 4;
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_clock_zone(_state: &mut State) -> bool {
    unsafe { tzset() };
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_monotonic(_state: &mut State) -> f64 {
    let mut now = [0; 2];
    unsafe { clock_gettime(MONOTONIC, &raw mut now) };
    let [seconds, rest] = now.map(|part| u64::try_from(part).unwrap_or(0));
    (Duration::from_secs(seconds) + Duration::from_nanos(rest)).as_secs_f64()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_pause(state: &mut State, seconds: f64) -> bool {
    flush(state);
    std::thread::sleep(Duration::try_from_secs_f64(seconds).unwrap_or(Duration::ZERO));
    false
}

#[unsafe(no_mangle)]
extern "C" fn tt_entropy(_state: &mut State) -> i64 {
    RandomState::new().build_hasher().finish().cast_signed()
}
