use std::ffi::{c_char, c_int};

use crate::processes::shown;
use crate::state::{State, Str};

const WORDS: usize = 16;
const ECHO: u32 = 8;
const AT_ONCE: c_int = 2;
const LOCAL_FLAGS: usize = if cfg!(target_os = "macos") { 6 } else { 3 };
const PART: usize = if cfg!(target_os = "macos") { 256 } else { 65 };
const PARTS: usize = 6;

unsafe extern "C" {
    fn tcgetattr(file: c_int, into: *mut u32) -> c_int;
    fn tcsetattr(file: c_int, when: c_int, from: *const u32) -> c_int;
    fn uname(into: *mut c_char) -> c_int;
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
unsafe extern "C" {
    fn gnu_get_libc_version() -> *const c_char;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_terminal_keep(_state: &mut State, file: i64, into: *mut i64) -> bool {
    let file = c_int::try_from(file).unwrap_or(-1);
    unsafe { tcgetattr(file, into.cast()) == 0 }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_terminal_set(_state: &mut State, file: i64, from: *const i64, hides: bool) -> bool {
    let file = c_int::try_from(file).unwrap_or(-1);
    let mut held = [0_i64; WORDS];
    unsafe { held.as_mut_ptr().copy_from_nonoverlapping(from, WORDS) };
    let flags: *mut u32 = held.as_mut_ptr().cast();
    unsafe {
        if hides {
            *flags.add(LOCAL_FLAGS) &= !ECHO;
        }
        tcsetattr(file, AT_ONCE, flags) == 0
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_machine_part(state: &mut State, part: i64) -> Str {
    let mut room = [0; PART * PARTS];
    let failed = unsafe { uname(room.as_mut_ptr()) } != 0;
    let part = usize::try_from(part).ok().filter(|part| *part < PARTS && !failed);
    shown(state, part.map_or(std::ptr::null(), |part| room[part * PART..].as_ptr()))
}

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn library_version() -> *const c_char {
    unsafe { gnu_get_libc_version() }
}

#[cfg(not(all(target_os = "linux", target_env = "gnu")))]
const fn library_version() -> *const c_char {
    std::ptr::null()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_library_version(state: &mut State) -> Str {
    shown(state, library_version())
}
