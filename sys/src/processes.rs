use std::ffi::{CStr, CString, OsStr, OsString, c_char, c_int, c_long, c_ulong, c_ushort};
use std::fs::File;
use std::io::{Error, Read, Result};
use std::os::fd::IntoRawFd;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::PermissionsExt;
use std::os::unix::process::CommandExt;
use std::process::Command;

use crate::files::{lent, told};
use crate::state::{State, Str, Text};
use crate::strings::size;

const PROCESSORS: c_int = if cfg!(target_os = "macos") { 58 } else { 84 };
const HOME: usize = if cfg!(target_os = "macos") { 6 } else { 4 };
const REFUSED: i64 = -1000;
const WINDOW: c_ulong = if cfg!(target_os = "macos") { 0x4008_7468 } else { 0x5413 };
const CLOSED_LATER: c_int = if cfg!(target_os = "macos") { 0x0100_0000 } else { 0o2_000_000 };

unsafe extern "C" {
    fn getpgid(of: c_int) -> c_int;
    fn getsid(of: c_int) -> c_int;
    fn setsid() -> c_int;
    fn getuid() -> u32;
    fn geteuid() -> u32;
    fn getgid() -> u32;
    fn getegid() -> u32;
    fn umask(mask: c_int) -> c_int;
    fn nice(by: c_int) -> c_int;
    fn kill(of: c_int, signal: c_int) -> c_int;
    fn killpg(of: c_int, signal: c_int) -> c_int;
    fn system(command: *const c_char) -> c_int;
    fn sysconf(name: c_int) -> c_long;
    fn getlogin() -> *const c_char;
    fn getpwuid(user: u32) -> *const *const c_char;
    fn getpwnam(name: *const c_char) -> *const *const c_char;
    fn getgrgid(group: u32) -> *const *const c_char;
    fn _exit(status: c_int) -> !;
    fn open(path: *const c_char, flags: c_int, ...) -> c_int;
    fn dup2(from: c_int, to: c_int) -> c_int;
    fn ioctl(file: c_int, what: c_ulong, ...) -> c_int;
    fn setenv(name: *const c_char, value: *const c_char, replaces: c_int) -> c_int;
    fn unsetenv(name: *const c_char) -> c_int;
}

fn small(number: i64) -> c_int {
    c_int::try_from(number).unwrap_or(c_int::MAX)
}

fn done(number: c_int) -> i64 {
    told(if number < 0 { Err(Error::last_os_error()) } else { Ok(i64::from(number)) })
}

fn text(given: Text) -> CString {
    CString::new(given.bytes()).unwrap_or_default()
}

fn shared(number: i64) -> Result<i64> {
    Ok(i64::from(lent(number).try_clone()?.into_raw_fd()))
}

fn shown(state: &mut State, given: *const c_char) -> Str {
    let given = if given.is_null() { c"" } else { unsafe { CStr::from_ptr(given) } };
    Str::new(state, &given.to_string_lossy())
}

fn piped(into: *mut i64) -> Result<i64> {
    let (from, to) = std::io::pipe()?;
    unsafe {
        into.write(i64::from(from.into_raw_fd()));
        into.add(1).write(i64::from(to.into_raw_fd()));
    }
    Ok(0)
}

fn parts(all: &[u8]) -> impl Iterator<Item = &OsStr> {
    all.split_inclusive(|byte| *byte == 0)
        .map(|part| OsStr::from_bytes(part.strip_suffix(&[0]).unwrap_or(part)))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_known(_state: &mut State, which: i64) -> i64 {
    unsafe {
        match which {
            0 => i64::from(std::process::id()),
            1 => i64::from(std::os::unix::process::parent_id()),
            2 => i64::from(getuid()),
            3 => i64::from(geteuid()),
            4 => i64::from(getgid()),
            5 => i64::from(getegid()),
            6 => done(setsid()),
            _ => sysconf(PROCESSORS),
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_group(_state: &mut State, of: i64, is_session: bool) -> i64 {
    done(unsafe { if is_session { getsid(small(of)) } else { getpgid(small(of)) } })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_signal(_state: &mut State, of: i64, signal: i64, is_group: bool) -> i64 {
    let (of, signal) = (small(of), small(signal));
    done(unsafe { if is_group { killpg(of, signal) } else { kill(of, signal) } })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_mask(_state: &mut State, mask: i64) -> i64 {
    i64::from(unsafe { umask(small(mask & 0o777)) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_nice(_state: &mut State, by: i64) -> i64 {
    let wanted = i64::from(unsafe { nice(0) }).saturating_add(by).max(-20);
    let now = i64::from(unsafe { nice(small(by)) });
    if now == -1 && wanted != -1 { REFUSED } else { now }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_shell(_state: &mut State, command: Text) -> i64 {
    i64::from(unsafe { system(text(command).as_ptr()) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_leave(_state: &mut State, status: i64) -> bool {
    unsafe { _exit(small(status & 255)) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_abort(_state: &mut State) -> bool {
    std::process::abort()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_process_login(state: &mut State) -> Str {
    shown(state, unsafe { getlogin() })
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
unsafe extern "C" fn tt_process_become(
    _state: &mut State,
    path: Text,
    words: Text,
    pairs: Text,
    has: bool,
) -> i64 {
    let mut words = parts(words.bytes());
    let mut command = Command::new(path.read());
    command.arg0(words.next().unwrap_or_default()).args(words);
    if has {
        let known = parts(pairs.bytes()).filter_map(|pair| {
            let at = pair.as_bytes().iter().skip(1).position(|byte| *byte == b'=')? + 1;
            Some((OsStr::from_bytes(&pair.as_bytes()[..at]), OsStr::from_bytes(&pair.as_bytes()[at + 1..])))
        });
        command.env_clear().envs(known);
    }
    told(Err(command.exec()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_make(_state: &mut State, path: Text, flags: i64, mode: i64) -> i64 {
    let mode = small(mode & 0o7777);
    done(unsafe { open(text(path).as_ptr(), small(flags) | CLOSED_LATER, mode) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_share(_state: &mut State, file: i64) -> i64 {
    told(shared(file))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_stand_for(_state: &mut State, file: i64, other: i64) -> i64 {
    done(unsafe { dup2(small(file), small(other)) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_pipe(_state: &mut State, into: *mut i64) -> i64 {
    told(piped(into))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_sync(_state: &mut State, file: i64) -> i64 {
    told(lent(file).sync_all().map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_mode(_state: &mut State, file: i64, mode: i64) -> i64 {
    let mode = std::fs::Permissions::from_mode(u32::try_from(mode & 0o7777).unwrap_or(0));
    told(lent(file).set_permissions(mode).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_window_size(_state: &mut State, file: i64, into: *mut i64) -> i64 {
    let mut room: [c_ushort; 4] = [0; 4];
    let found = done(unsafe { ioctl(small(file), WINDOW, &raw mut room) });
    unsafe {
        into.write(i64::from(room[1]));
        into.add(1).write(i64::from(room[0]));
    }
    found
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_random_fill(_state: &mut State, into: Text, count: i64) -> i64 {
    let room = unsafe { std::slice::from_raw_parts_mut(into.start.cast_mut(), size(count)) };
    told(File::open("/dev/urandom").and_then(|mut from| from.read_exact(room)).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_env_all(state: &mut State) -> Str {
    let mut all = OsString::new();
    for (name, value) in std::env::vars_os() {
        let parts = [name.as_os_str(), OsStr::new("="), value.as_os_str(), OsStr::new("\0")];
        parts.iter().for_each(|part| all.push(part));
    }
    Str::new(state, &all.to_string_lossy())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_env_has(_state: &mut State, name: Text) -> bool {
    std::env::var_os(OsStr::from_bytes(name.bytes())).is_some()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_env_get(state: &mut State, name: Text) -> Str {
    let found = std::env::var_os(OsStr::from_bytes(name.bytes())).unwrap_or_default();
    Str::new(state, &found.to_string_lossy())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_env_put(_state: &mut State, name: Text, value: Text) -> i64 {
    done(unsafe { setenv(text(name).as_ptr(), text(value).as_ptr(), 1) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_env_drop(_state: &mut State, name: Text) -> i64 {
    done(unsafe { unsetenv(text(name).as_ptr()) })
}
