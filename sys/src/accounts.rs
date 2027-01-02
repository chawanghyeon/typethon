use std::ffi::c_char;

use crate::processes::{shown, text};
use crate::state::{State, Str, Text};

const HOME: usize = if cfg!(target_os = "macos") { 6 } else { 4 };
const NUMBER: usize = 2;

unsafe extern "C" {
    fn getuid() -> u32;
    fn getpwuid(user: u32) -> *const *const c_char;
    fn getpwnam(name: *const c_char) -> *const *const c_char;
    fn getgrgid(group: u32) -> *const *const c_char;
    fn getgrnam(name: *const c_char) -> *const *const c_char;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_owner_name(state: &mut State, number: i64, is_group: bool) -> Str {
    let id = u32::try_from(number).unwrap_or(u32::MAX);
    let entry = unsafe { if is_group { getgrgid(id) } else { getpwuid(id) } };
    let name = if entry.is_null() { std::ptr::null() } else { unsafe { entry.read() } };
    shown(state, name)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_home_of(state: &mut State, name: Text) -> Str {
    let of_user = name.bytes().is_empty();
    let entry = unsafe { if of_user { getpwuid(getuid()) } else { getpwnam(text(name).as_ptr()) } };
    let home = if entry.is_null() { std::ptr::null() } else { unsafe { entry.add(HOME).read() } };
    shown(state, home)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_owner_number(_state: &mut State, name: Text, is_group: bool) -> i64 {
    let name = text(name);
    let entry = unsafe { if is_group { getgrnam(name.as_ptr()) } else { getpwnam(name.as_ptr()) } };
    if entry.is_null() { -1 } else { i64::from(unsafe { entry.add(NUMBER).cast::<u32>().read() }) }
}
