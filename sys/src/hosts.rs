use std::ffi::{CStr, c_char, c_int, c_void};

use crate::processes::{done, shown, small, text};
use crate::state::{State, Str, Text};

const ROOM: usize = 64;

#[repr(C)]
struct Entry {
    name: *const c_char,
    aliases: *const *const c_char,
    family: c_int,
    size: c_int,
    addresses: *const *const c_char,
}

unsafe extern "C" {
    fn gethostbyname(name: *const c_char) -> *const Entry;
    fn gethostbyaddr(address: *const c_void, size: u32, family: c_int) -> *const Entry;
    fn hstrerror(code: c_int) -> *const c_char;
    fn inet_ntop(family: c_int, from: *const c_void, into: *mut c_char, room: u32) -> *const c_char;
    fn inet_pton(family: c_int, from: *const c_char, into: *mut c_void) -> c_int;
    fn inet_aton(from: *const c_char, into: *mut c_void) -> c_int;
    fn gethostname(into: *mut c_char, room: usize) -> c_int;
}

#[cfg(target_os = "macos")]
fn why() -> c_int {
    unsafe extern "C" {
        static h_errno: c_int;
    }
    unsafe { h_errno }
}

#[cfg(not(target_os = "macos"))]
fn why() -> c_int {
    unsafe extern "C" {
        fn __h_errno_location() -> *const c_int;
    }
    unsafe { *__h_errno_location() }
}

pub(crate) fn address_text(family: c_int, bytes: &[u8]) -> String {
    let mut room = [0; ROOM];
    let long = u32::try_from(ROOM).unwrap_or(0);
    let made = unsafe { inet_ntop(family, bytes.as_ptr().cast(), room.as_mut_ptr(), long) };
    if made.is_null() {
        return String::new();
    }
    unsafe { CStr::from_ptr(made) }.to_string_lossy().into_owned()
}

unsafe fn names(mut from: *const *const c_char) -> Vec<String> {
    let mut all = Vec::new();
    while let Some(name) = unsafe { from.as_ref() }.filter(|name| !name.is_null()) {
        all.push(unsafe { CStr::from_ptr(*name) }.to_string_lossy().into_owned());
        from = unsafe { from.add(1) };
    }
    all
}

unsafe fn told(entry: &Entry) -> String {
    let mut all = vec![unsafe { CStr::from_ptr(entry.name) }.to_string_lossy().into_owned()];
    all.extend(unsafe { names(entry.aliases) });
    all.push(String::new());
    let mut from = entry.addresses;
    while let Some(one) = unsafe { from.as_ref() }.filter(|one| !one.is_null()) {
        let long = usize::try_from(entry.size).unwrap_or(0);
        all.push(address_text(entry.family, unsafe { std::slice::from_raw_parts(one.cast(), long) }));
        from = unsafe { from.add(1) };
    }
    all.join("\n")
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_host_entry(state: &mut State, name: Text, family: i64, wrong: *mut i64) -> Str {
    let name = text(name);
    let mut raw = [0_u8; 16];
    let entry = unsafe {
        if family == 0 {
            gethostbyname(name.as_ptr())
        } else {
            inet_pton(small(family), name.as_ptr(), raw.as_mut_ptr().cast());
            gethostbyaddr(raw.as_ptr().cast(), if family == 2 { 4 } else { 16 }, small(family))
        }
    };
    if let Some(entry) = unsafe { entry.as_ref() } {
        let all = unsafe { told(entry) };
        return Str::new(state, &all);
    }
    let code = why();
    unsafe { wrong.write(i64::from(code)) };
    shown(state, unsafe { hstrerror(code) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_host_name(state: &mut State, wrong: *mut i64) -> Str {
    let mut room = [0; 1025];
    let found = done(unsafe { gethostname(room.as_mut_ptr(), room.len() - 1) });
    unsafe { wrong.write(found) };
    shown(state, room.as_ptr())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_address_shown(state: &mut State, family: i64, bytes: Text) -> Str {
    Str::new(state, &address_text(small(family), bytes.bytes()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_address_read(
    state: &mut State,
    family: i64,
    given: Text,
    loosely: bool,
    found: *mut i64,
) -> Str {
    let given = text(given);
    let mut raw = [0_u8; 16];
    let into = raw.as_mut_ptr().cast();
    let code = unsafe {
        if loosely { inet_aton(given.as_ptr(), into) } else { inet_pton(small(family), given.as_ptr(), into) }
    };
    unsafe { found.write(if code < 0 { done(code) } else { i64::from(code) }) };
    Str::held(state, &raw[..if family == 2 { 4 } else { 16 }])
}
