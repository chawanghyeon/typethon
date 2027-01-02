use std::ffi::{c_int, c_void};
use std::io::Error;
use std::os::fd::{AsRawFd, FromRawFd, IntoRawFd, OwnedFd};

use crate::files::lent;
use crate::output::flush;
use crate::processes::{done, small};
use crate::state::State;
use crate::strings::{signed, size};

const MOST: usize = 64;
const ROOM: c_int = 64;
const READS: i64 = 1;
const WRITES: i64 = 2;
const ENDS: i64 = 4;

unsafe extern "C" {
    fn signal(number: c_int, how: usize) -> usize;
}

#[cfg(target_os = "macos")]
mod queue {
    use super::{ENDS, Error, FromRawFd, MOST, OwnedFd, READS, ROOM, WRITES, c_int, c_void, signed, small};

    const ADDED: u16 = 1;
    const ON_CHANGE: u16 = 0x20;
    const ENDED: u16 = 0x8000;
    const READ: i16 = -1;
    const WRITE: i16 = -2;
    const CHILD: i16 = -5;
    const SIGNAL: i16 = -6;
    const EXITS: u32 = 0x8000_0000;

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Event {
        of: usize,
        filter: i16,
        flags: u16,
        asked: u32,
        data: isize,
        number: *mut c_void,
    }

    #[repr(C)]
    struct Span {
        seconds: i64,
        nanos: i64,
    }

    unsafe extern "C" {
        fn kqueue() -> c_int;
        fn kevent(
            queue: c_int,
            changes: *const Event,
            count: c_int,
            into: *mut Event,
            room: c_int,
            limit: *const Span,
        ) -> c_int;
    }

    const NONE: Event = Event { of: 0, filter: 0, flags: 0, asked: 0, data: 0, number: std::ptr::null_mut() };

    pub(super) fn open() -> Result<OwnedFd, Error> {
        let made = unsafe { kqueue() };
        if made < 0 { Err(Error::last_os_error()) } else { Ok(unsafe { OwnedFd::from_raw_fd(made) }) }
    }

    fn told(queue: c_int, changes: &[Event]) -> Result<(), Error> {
        let (none, count) = (std::ptr::null_mut(), small(signed(changes.len())));
        let found = unsafe { kevent(queue, changes.as_ptr(), count, none, 0, std::ptr::null()) };
        if found < 0 { Err(Error::last_os_error()) } else { Ok(()) }
    }

    pub(super) fn add(queue: c_int, file: i64, number: i64, bits: i64) -> Result<(), Error> {
        let of = usize::try_from(file).unwrap_or(usize::MAX);
        let number = std::ptr::without_provenance_mut(usize::try_from(number).unwrap_or(0));
        for (bit, filter) in [(READS, READ), (WRITES, WRITE)] {
            if bits & bit != 0 {
                told(queue, &[Event { of, filter, flags: ADDED | ON_CHANGE, number, ..NONE }])?;
            }
        }
        Ok(())
    }

    pub(super) fn wait(queue: c_int, seconds: f64, mut each: impl FnMut(i64, i64)) -> c_int {
        let whole = std::time::Duration::try_from_secs_f64(seconds).unwrap_or_default();
        let limit = Span { seconds: whole.as_secs().cast_signed(), nanos: i64::from(whole.subsec_nanos()) };
        let mut found = [NONE; MOST];
        let count = unsafe { kevent(queue, std::ptr::null(), 0, found.as_mut_ptr(), ROOM, &raw const limit) };
        for event in found.iter().take(usize::try_from(count).unwrap_or(0)) {
            let bit = if event.filter == WRITE { WRITES } else { READS };
            let ends = if event.flags & ENDED == 0 { 0 } else { ENDS };
            each(signed(event.number.addr()), bit | ends);
        }
        count
    }

    pub(super) fn child(pid: i64) -> Result<OwnedFd, Error> {
        let queue = open()?;
        let of = usize::try_from(pid).unwrap_or(usize::MAX);
        let change = Event { of, filter: CHILD, flags: ADDED, asked: EXITS, ..NONE };
        told(std::os::fd::AsRawFd::as_raw_fd(&queue), &[change])?;
        Ok(queue)
    }

    pub(super) fn heard(number: i64) -> Result<OwnedFd, Error> {
        let queue = open()?;
        let of = usize::try_from(number).unwrap_or(usize::MAX);
        let change = Event { of, filter: SIGNAL, flags: ADDED | ON_CHANGE, ..NONE };
        told(std::os::fd::AsRawFd::as_raw_fd(&queue), &[change])?;
        Ok(queue)
    }

    pub(super) fn taken(file: c_int) -> bool {
        wait(file, 0.0, |_, _| {}) > 0
    }

    pub(super) fn let_go(_number: i64) {}
}

#[cfg(target_os = "linux")]
mod queue {
    use super::{ENDS, Error, FromRawFd, MOST, OwnedFd, READS, ROOM, WRITES, c_int, c_void, small};

    const LATER: c_int = 0x8_0000;
    const AT_ONCE: c_int = 0x800;
    const ADDED: c_int = 1;
    const IN: u32 = 1;
    const OUT: u32 = 4;
    const WRONG: u32 = 8;
    const LEFT: u32 = 0x10;
    const HALF: u32 = 0x2000;
    const ON_CHANGE: u32 = 1 << 31;
    const CHILD_FILE: i64 = 434;
    const BLOCK: c_int = 0;
    const UNBLOCK: c_int = 1;

    #[cfg_attr(target_arch = "x86_64", repr(C, packed))]
    #[cfg_attr(not(target_arch = "x86_64"), repr(C))]
    #[derive(Clone, Copy)]
    struct Event {
        bits: u32,
        number: i64,
    }

    unsafe extern "C" {
        fn epoll_create1(flags: c_int) -> c_int;
        fn epoll_ctl(queue: c_int, how: c_int, file: c_int, event: *mut Event) -> c_int;
        fn epoll_wait(queue: c_int, into: *mut Event, room: c_int, millis: c_int) -> c_int;
        fn syscall(number: i64, ...) -> i64;
        fn signalfd(file: c_int, mask: *const [u64; 16], flags: c_int) -> c_int;
        fn pthread_sigmask(how: c_int, mask: *const [u64; 16], old: *mut c_void) -> c_int;
        fn read(file: c_int, into: *mut u8, room: usize) -> isize;
    }

    fn owned(made: c_int) -> Result<OwnedFd, Error> {
        if made < 0 { Err(Error::last_os_error()) } else { Ok(unsafe { OwnedFd::from_raw_fd(made) }) }
    }

    pub(super) fn open() -> Result<OwnedFd, Error> {
        owned(unsafe { epoll_create1(LATER) })
    }

    pub(super) fn add(queue: c_int, file: i64, number: i64, bits: i64) -> Result<(), Error> {
        let reads = if bits & READS == 0 { 0 } else { IN | HALF };
        let writes = if bits & WRITES == 0 { 0 } else { OUT };
        let mut event = Event { bits: reads | writes | ON_CHANGE, number };
        let found = unsafe { epoll_ctl(queue, ADDED, small(file), &raw mut event) };
        if found < 0 { Err(Error::last_os_error()) } else { Ok(()) }
    }

    pub(super) fn wait(queue: c_int, seconds: f64, mut each: impl FnMut(i64, i64)) -> c_int {
        let whole = std::time::Duration::try_from_secs_f64(seconds).unwrap_or_default();
        let millis = i64::try_from(whole.as_nanos().div_ceil(1_000_000)).unwrap_or(i64::MAX);
        let mut found = [Event { bits: 0, number: 0 }; MOST];
        let count = unsafe { epoll_wait(queue, found.as_mut_ptr(), ROOM, small(millis)) };
        for event in found.iter().take(usize::try_from(count).unwrap_or(0)) {
            let bits = event.bits;
            let ends = if bits & (WRONG | LEFT | HALF) == 0 { 0 } else { ENDS };
            let reads = if bits & IN == 0 { 0 } else { READS };
            let writes = if bits & OUT == 0 { 0 } else { WRITES };
            each(event.number, reads | writes | ends);
        }
        count
    }

    pub(super) fn child(pid: i64) -> Result<OwnedFd, Error> {
        owned(small(unsafe { syscall(CHILD_FILE, pid, 0_i64) }))
    }

    fn only(number: i64) -> [u64; 16] {
        let mut mask = [0; 16];
        mask[0] = 1_u64 << (number - 1).clamp(0, 63);
        mask
    }

    pub(super) fn heard(number: i64) -> Result<OwnedFd, Error> {
        let mask = only(number);
        unsafe { pthread_sigmask(BLOCK, &raw const mask, std::ptr::null_mut()) };
        owned(unsafe { signalfd(-1, &raw const mask, LATER | AT_ONCE) })
    }

    pub(super) fn taken(file: c_int) -> bool {
        let mut told = [0; 128];
        unsafe { read(file, told.as_mut_ptr(), told.len()) > 0 }
    }

    pub(super) fn let_go(number: i64) {
        unsafe { pthread_sigmask(UNBLOCK, &raw const only(number), std::ptr::null_mut()) };
    }
}

fn number_of(made: Result<OwnedFd, Error>) -> i64 {
    match made {
        Ok(file) => i64::from(file.into_raw_fd()),
        Err(error) => wrong(&error),
    }
}

fn wrong(error: &Error) -> i64 {
    -i64::from(error.raw_os_error().unwrap_or(5))
}

#[unsafe(no_mangle)]
extern "C" fn tt_watches_open(_state: &mut State) -> i64 {
    number_of(queue::open())
}

#[unsafe(no_mangle)]
extern "C" fn tt_watch_add(_state: &mut State, queue: i64, file: i64, number: i64, bits: i64) -> i64 {
    queue::add(small(queue), file, number, bits).map_or_else(|error| wrong(&error), |()| 0)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_watches_wait(
    state: &mut State,
    queue: i64,
    into: *mut i64,
    room: i64,
    seconds: f64,
) -> i64 {
    if seconds > 0.0 {
        flush(state);
    }
    let into = unsafe { std::slice::from_raw_parts_mut(into, size(room) * 2) };
    let mut pairs = into.chunks_exact_mut(2);
    let count = queue::wait(small(queue), seconds, |number, bits| {
        if let Some(pair) = pairs.next() {
            pair.copy_from_slice(&[number, bits]);
        }
    });
    i64::from(count.max(0)).min(room)
}

#[unsafe(no_mangle)]
extern "C" fn tt_child_file(_state: &mut State, pid: i64) -> i64 {
    number_of(queue::child(pid))
}

extern "C" fn hear_nothing(_number: c_int) {}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_signal_file(_state: &mut State, number: i64, before: *mut i64) -> i64 {
    let old = unsafe { signal(small(number), hear_nothing as *const () as usize) };
    if old == usize::MAX {
        return wrong(&Error::last_os_error());
    }
    unsafe { before.write(signed(old)) };
    number_of(queue::heard(number))
}

#[unsafe(no_mangle)]
extern "C" fn tt_signal_taken(_state: &mut State, file: i64) -> bool {
    queue::taken(lent(file).as_raw_fd())
}

#[unsafe(no_mangle)]
extern "C" fn tt_signal_left(_state: &mut State, number: i64, before: i64) -> i64 {
    queue::let_go(number);
    let old = unsafe { signal(small(number), size(before)) };
    done(if old == usize::MAX { -1 } else { 0 })
}
