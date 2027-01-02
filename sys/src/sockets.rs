use std::ffi::{CStr, CString, c_char, c_int, c_ulong, c_void};
use std::fmt::Write;
use std::io::{Error, Write as _};
use std::net::{Ipv4Addr, Ipv6Addr};
use std::os::fd::IntoRawFd;
use std::os::unix::net::UnixStream;
use std::str::FromStr;

use crate::children::again;
use crate::hosts::address_text;
use crate::interrupts::{stops, unheard};
use crate::processes::{done, small, text};
use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

const ROOM: usize = 128;
const PATH: usize = 2;
const V4: i64 = 2;
const V6: i64 = if cfg!(target_os = "macos") { 30 } else { 10 };
const UNIX: i64 = 1;
const PARTS: usize = 6;
const CLOSED_LATER: c_ulong = if cfg!(target_os = "macos") { 0x2000_6601 } else { 0x5451 };
const NO_SIGNAL: c_int = if cfg!(target_os = "macos") { 0 } else { 0x4000 };

#[repr(C)]
struct Found {
    flags: c_int,
    family: c_int,
    kind: c_int,
    proto: c_int,
    size: u32,
    #[cfg(target_os = "macos")]
    name: *const c_char,
    address: *const u8,
    #[cfg(not(target_os = "macos"))]
    name: *const c_char,
    next: *const Self,
}

unsafe extern "C" {
    fn ioctl(file: c_int, what: c_ulong, ...) -> c_int;
    fn socket(family: c_int, kind: c_int, proto: c_int) -> c_int;
    fn socketpair(family: c_int, kind: c_int, proto: c_int, into: *mut c_int) -> c_int;
    fn bind(file: c_int, address: *const u8, size: u32) -> c_int;
    fn connect(file: c_int, address: *const u8, size: u32) -> c_int;
    fn listen(file: c_int, backlog: c_int) -> c_int;
    fn accept(file: c_int, address: *mut u8, size: *mut u32) -> c_int;
    fn shutdown(file: c_int, how: c_int) -> c_int;
    fn getsockname(file: c_int, address: *mut u8, size: *mut u32) -> c_int;
    fn getpeername(file: c_int, address: *mut u8, size: *mut u32) -> c_int;
    fn setsockopt(file: c_int, level: c_int, name: c_int, value: *const c_void, size: u32) -> c_int;
    fn getsockopt(file: c_int, level: c_int, name: c_int, value: *mut c_void, size: *mut u32) -> c_int;
    fn recvfrom(
        file: c_int,
        into: *mut u8,
        room: usize,
        flags: c_int,
        address: *mut u8,
        size: *mut u32,
    ) -> isize;
    fn sendto(
        file: c_int,
        from: *const u8,
        count: usize,
        flags: c_int,
        address: *const u8,
        size: u32,
    ) -> isize;
    fn getaddrinfo(
        host: *const c_char,
        service: *const c_char,
        hints: *const Found,
        into: *mut *const Found,
    ) -> c_int;
    fn freeaddrinfo(found: *const Found);
    fn gai_strerror(code: c_int) -> *const c_char;
}

#[repr(C, align(8))]
struct Address {
    bytes: [u8; ROOM],
    size: u32,
}

impl Address {
    const fn new() -> Self {
        Self { bytes: [0; ROOM], size: 128 }
    }

    fn family(&self) -> i64 {
        i64::from(if cfg!(target_os = "macos") { self.bytes[1] } else { self.bytes[0] })
    }

    fn put(&mut self, at: usize, part: &[u8]) {
        for (into, from) in self.bytes.iter_mut().skip(at).zip(part) {
            *into = *from;
        }
    }

    fn of_family(family: i64, long: usize) -> Self {
        let mut made = Self::new();
        made.size = u32::try_from(long).unwrap_or(0);
        let family = family.to_ne_bytes();
        let family = if cfg!(target_endian = "little") { family[0] } else { family[7] };
        if cfg!(target_os = "macos") {
            made.bytes[0] = made.size.to_le_bytes()[0];
            made.bytes[1] = family;
        } else {
            made.bytes[0] = family;
        }
        made
    }

    fn at_path(path: &[u8]) -> Self {
        let is_named = path.first().is_some_and(|byte| *byte != 0);
        let mut made = Self::of_family(UNIX, PATH + path.len() + usize::from(is_named));
        made.put(PATH, path);
        made
    }

    fn told(host: &str, parts: &[i64]) -> Option<Self> {
        let number = |at: usize| u32::try_from(parts[at]).unwrap_or(0);
        let port = u16::try_from(parts[1]).unwrap_or(0).to_be_bytes();
        if parts[0] == V6 {
            let mut made = Self::of_family(V6, 28);
            made.put(2, &port);
            made.put(4, &number(2).to_be_bytes());
            made.put(8, &Ipv6Addr::from_str(host).ok()?.octets());
            made.put(24, &number(3).to_ne_bytes());
            return Some(made);
        }
        let mut made = Self::of_family(V4, 16);
        made.put(2, &port);
        made.put(4, &Ipv4Addr::from_str(host).ok()?.octets());
        Some(made)
    }

    fn part<const N: usize>(&self, at: usize) -> [u8; N] {
        let mut part = [0; N];
        for (into, from) in part.iter_mut().zip(&self.bytes[at..]) {
            *into = *from;
        }
        part
    }

    fn host(&self, parts: &mut [i64]) -> String {
        parts[0] = self.family();
        parts[1] = i64::from(u16::from_be_bytes(self.part(2)));
        if parts[0] == V6 {
            parts[2] = i64::from(u32::from_be_bytes(self.part(4)));
            parts[3] = i64::from(u32::from_ne_bytes(self.part(24)));
            return address_text(small(V6), &self.part::<16>(8));
        }
        if parts[0] == V4 { address_text(small(V4), &self.part::<4>(4)) } else { String::new() }
    }

    fn path(&self) -> &[u8] {
        let whole = &self.bytes[PATH..(self.size as usize).clamp(PATH, ROOM)];
        if whole.first() == Some(&0) {
            return if cfg!(target_os = "macos") { &[] } else { whole };
        }
        whole.split(|byte| *byte == 0).next().unwrap_or_default()
    }

    fn shown(&self, state: &mut State, parts: *mut i64) -> Str {
        let host = self.host(unsafe { std::slice::from_raw_parts_mut(parts, PARTS) });
        if self.family() == UNIX { Str::held(state, self.path()) } else { Str::new(state, &host) }
    }
}

unsafe fn given(host: Text, parts: *const i64) -> Option<Address> {
    let parts = unsafe { std::slice::from_raw_parts(parts, PARTS) };
    if parts[0] == UNIX { Some(Address::at_path(host.bytes())) } else { Address::told(host.read(), parts) }
}

fn opened(file: i64) -> i64 {
    if file >= 0 {
        unsafe { ioctl(small(file), CLOSED_LATER) };
        if cfg!(target_os = "macos") {
            unsafe { set(file, 0xffff, 0x1022, 1) };
        }
    }
    file
}

unsafe fn set(file: i64, level: i64, name: i64, value: i64) -> i64 {
    let value = small(value);
    let long = u32::try_from(size_of::<c_int>()).unwrap_or(0);
    done(unsafe { setsockopt(small(file), small(level), small(name), (&raw const value).cast(), long) })
}

fn wrong() -> i64 {
    -i64::from(Error::last_os_error().raw_os_error().unwrap_or(5))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_open(_state: &mut State, family: i64, kind: i64, proto: i64) -> i64 {
    opened(done(unsafe { socket(small(family), small(kind), small(proto)) }))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_bind(_state: &mut State, file: i64, host: Text, parts: *const i64) -> i64 {
    let Some(at) = (unsafe { given(host, parts) }) else { return -22 };
    done(unsafe { bind(small(file), at.bytes.as_ptr(), at.size) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_connect(_state: &mut State, file: i64, host: Text, parts: *const i64) -> i64 {
    let Some(at) = (unsafe { given(host, parts) }) else { return -22 };
    done(unsafe { connect(small(file), at.bytes.as_ptr(), at.size) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_listen(_state: &mut State, file: i64, backlog: i64) -> i64 {
    done(unsafe { listen(small(file), small(backlog)) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_shut(_state: &mut State, file: i64, how: i64) -> i64 {
    done(unsafe { shutdown(small(file), small(how)) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_accept(_state: &mut State, file: i64) -> i64 {
    opened(again(|| unsafe { accept(small(file), std::ptr::null_mut(), std::ptr::null_mut()) }))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_where(state: &mut State, file: i64, of_peer: bool, parts: *mut i64) -> Str {
    let mut at = Address::new();
    let ask = if of_peer { getpeername } else { getsockname };
    let found = unsafe { ask(small(file), at.bytes.as_mut_ptr(), &raw mut at.size) };
    if found < 0 {
        unsafe { parts.write(wrong()) };
        return Str::new(state, "");
    }
    at.shown(state, parts)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_option(_state: &mut State, file: i64, level: i64, name: i64, value: i64) -> i64 {
    unsafe { set(file, level, name, value) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_told(
    _state: &mut State,
    file: i64,
    level: i64,
    name: i64,
    into: *mut i64,
) -> i64 {
    let mut value: c_int = 0;
    let mut long = u32::try_from(size_of::<c_int>()).unwrap_or(0);
    let found =
        unsafe { getsockopt(small(file), small(level), small(name), (&raw mut value).cast(), &raw mut long) };
    unsafe { into.write(i64::from(value)) };
    done(found)
}

fn moved(mut work: impl FnMut() -> isize) -> i64 {
    loop {
        let count = work();
        if count >= 0 {
            return signed(count.unsigned_abs());
        }
        if stops(&Error::last_os_error()) {
            return wrong();
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_take_from(
    state: &mut State,
    file: i64,
    into: Text,
    room: i64,
    parts: *mut i64,
) -> Str {
    let mut at = Address::new();
    let (start, flags) = (into.start.cast_mut(), small(unsafe { parts.add(1).read() }));
    let count = moved(|| unsafe {
        at.size = 128;
        recvfrom(small(file), start, size(room), flags, at.bytes.as_mut_ptr(), &raw mut at.size)
    });
    let host = at.shown(state, parts);
    unsafe { parts.add(4).write(count) };
    host
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_give(_state: &mut State, file: i64, from: Text, at: i64, count: i64) -> i64 {
    let none = std::ptr::null();
    moved(|| unsafe { sendto(small(file), from.start.add(size(at)), size(count), NO_SIGNAL, none, 0) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_give_to(
    _state: &mut State,
    file: i64,
    from: Text,
    host: Text,
    parts: *const i64,
) -> i64 {
    let (data, flags) = (from.bytes(), small(unsafe { parts.add(4).read() }) | NO_SIGNAL);
    if unsafe { parts.read() } == 0 {
        let none = std::ptr::null();
        return moved(|| unsafe { sendto(small(file), data.as_ptr(), data.len(), flags, none, 0) });
    }
    let Some(at) = (unsafe { given(host, parts) }) else { return -22 };
    moved(|| unsafe { sendto(small(file), data.as_ptr(), data.len(), flags, at.bytes.as_ptr(), at.size) })
}

unsafe fn listed(mut one: *const Found) -> String {
    let mut all = String::new();
    while let Some(found) = unsafe { one.as_ref() } {
        let long = (found.size as usize).min(ROOM);
        let mut at = Address::new();
        at.put(0, unsafe { std::slice::from_raw_parts(found.address, long) });
        let mut parts = [0; PARTS];
        let host = at.host(&mut parts);
        let name = if found.name.is_null() {
            String::new()
        } else {
            unsafe { CStr::from_ptr(found.name) }.to_string_lossy().into_owned()
        };
        let (kind, proto) = (found.kind, found.proto);
        let [family, port, flow, scope, ..] = parts;
        let _ = writeln!(all, "{family}\t{kind}\t{proto}\t{name}\t{host}\t{port}\t{flow}\t{scope}");
        one = found.next;
    }
    all
}

struct Asked {
    host: Option<CString>,
    service: Option<CString>,
    how: [c_int; 4],
}

impl Asked {
    unsafe fn read(host: Option<Text>, service: Text, plan: *const i64) -> Self {
        let service = Some(service).filter(|name| !name.bytes().is_empty());
        let plan = unsafe { std::slice::from_raw_parts(plan, 4) };
        let how = std::array::from_fn(|at| small(plan[at]));
        Asked { host: host.map(text), service: service.map(text), how }
    }

    fn found(&self) -> (c_int, String) {
        let [family, kind, proto, flags] = self.how;
        let (name, address, next) = (std::ptr::null(), std::ptr::null(), std::ptr::null());
        let hints = Found { flags, family, kind, proto, size: 0, name, address, next };
        let start = |given: &Option<CString>| given.as_ref().map_or(std::ptr::null(), |given| given.as_ptr());
        let mut found = std::ptr::null();
        unsafe {
            let code = getaddrinfo(start(&self.host), start(&self.service), &raw const hints, &raw mut found);
            if code != 0 {
                return (code, CStr::from_ptr(gai_strerror(code)).to_string_lossy().into_owned());
            }
            let all = listed(found);
            freeaddrinfo(found);
            (code, all)
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_find(
    state: &mut State,
    host: Text,
    has_host: bool,
    service: Text,
    plan: *mut i64,
) -> Str {
    let (code, all) = unsafe { Asked::read(has_host.then_some(host), service, plan) }.found();
    unsafe { plan.write(i64::from(code)) };
    Str::new(state, &all)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_ask(
    _state: &mut State,
    host: Text,
    has_host: bool,
    service: Text,
    plan: *const i64,
) -> i64 {
    let asked = unsafe { Asked::read(has_host.then_some(host), service, plan) };
    let answers = UnixStream::pair().and_then(|(here, mut there)| {
        let work = move || {
            let (code, all) = asked.found();
            there.write_all(format!("{code}\n{all}").as_bytes())
        };
        unheard(|| std::thread::Builder::new().stack_size(1 << 19).spawn(work))?;
        here.set_nonblocking(true)?;
        Ok(i64::from(here.into_raw_fd()))
    });
    crate::files::told(answers)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_net_pair(
    _state: &mut State,
    family: i64,
    kind: i64,
    proto: i64,
    into: *mut i64,
) -> i64 {
    let mut pair = [0; 2];
    let found = done(unsafe { socketpair(small(family), small(kind), small(proto), pair.as_mut_ptr()) });
    if found == 0 {
        unsafe {
            into.write(opened(i64::from(pair[0])));
            into.add(1).write(opened(i64::from(pair[1])));
        }
    }
    found
}
