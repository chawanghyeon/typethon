use std::ffi::{CString, c_char, c_int, c_ulong};
use std::io::{self, BufWriter, Error, Result, Write};

use crate::files::{lent, told};
use crate::processes::text;
use crate::state::{State, Text};

const ROOM: usize = 1 << 18;

fn copied(from: i64, to: i64) -> Result<i64> {
    let (from, to) = (lent(from), lent(to));
    let mut out = BufWriter::with_capacity(ROOM, &*to);
    io::copy(&mut &*from, &mut out)?;
    out.flush()?;
    Ok(0)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_copy(_state: &mut State, from: i64, to: i64) -> i64 {
    told(copied(from, to))
}

#[cfg(target_os = "macos")]
mod system {
    use super::{CString, Error, Result, c_char, c_int};
    use std::os::darwin::fs::MetadataExt;
    use std::path::Path;

    pub(super) type Count = u32;
    const UNKNOWN: [i32; 2] = [45, 102];

    unsafe extern "C" {
        fn chflags(path: *const c_char, flags: u32) -> c_int;
    }

    pub(super) fn extras(from: &CString, to: &CString) -> Result<()> {
        let known = std::fs::metadata(Path::new(&*from.to_string_lossy()))?;
        if unsafe { chflags(to.as_ptr(), known.st_flags()) } == 0 {
            return Ok(());
        }
        let error = Error::last_os_error();
        if error.raw_os_error().is_some_and(|code| UNKNOWN.contains(&code)) { Ok(()) } else { Err(error) }
    }
}

#[cfg(not(target_os = "macos"))]
mod system {
    use super::{CString, Error, Result, c_char, c_int};
    use std::ffi::CStr;

    pub(super) type Count = u64;
    const SKIPPED: [i32; 5] = [1, 13, 22, 61, 95];

    unsafe extern "C" {
        fn listxattr(path: *const c_char, into: *mut u8, room: usize) -> isize;
        fn getxattr(path: *const c_char, name: *const c_char, into: *mut u8, room: usize) -> isize;
        fn setxattr(
            path: *const c_char,
            name: *const c_char,
            of: *const u8,
            size: usize,
            how: c_int,
        ) -> c_int;
    }

    fn filled(read: impl Fn(*mut u8, usize) -> isize) -> Result<Vec<u8>> {
        let count = |found: isize| usize::try_from(found).map_err(|_| Error::last_os_error());
        let mut room = vec![0; count(read(std::ptr::null_mut(), 0))?];
        let size = count(read(room.as_mut_ptr(), room.len()))?;
        room.truncate(size);
        Ok(room)
    }

    fn one(from: &CString, to: &CString, name: &CStr) -> Result<()> {
        let value = filled(|into, room| unsafe { getxattr(from.as_ptr(), name.as_ptr(), into, room) })?;
        let done = unsafe { setxattr(to.as_ptr(), name.as_ptr(), value.as_ptr(), value.len(), 0) };
        if done == 0 { Ok(()) } else { Err(Error::last_os_error()) }
    }

    fn kept(done: Result<()>) -> Result<()> {
        done.or_else(|error| match error.raw_os_error() {
            Some(code) if SKIPPED.contains(&code) => Ok(()),
            _ => Err(error),
        })
    }

    pub(super) fn extras(from: &CString, to: &CString) -> Result<()> {
        let names = filled(|into, room| unsafe { listxattr(from.as_ptr(), into, room) });
        let Ok(names) = names else { return kept(names.map(drop)) };
        let mut each = names.split_inclusive(|byte| *byte == 0);
        each.try_for_each(|name| {
            CStr::from_bytes_with_nul(name).map_or(Ok(()), |name| kept(one(from, to, name)))
        })
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_extras(_state: &mut State, from: Text, to: Text) -> i64 {
    told(system::extras(&text(from), &text(to)).map(|()| 0))
}

#[repr(C)]
struct Disk {
    block: c_ulong,
    part: c_ulong,
    all: system::Count,
    free: system::Count,
    open: system::Count,
    rest: [u64; 16],
}

unsafe extern "C" {
    fn statvfs(path: *const c_char, into: *mut Disk) -> c_int;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_disk_sizes(_state: &mut State, path: Text, into: *mut i64) -> i64 {
    let mut disk = Disk { block: 0, part: 0, all: 0, free: 0, open: 0, rest: [0; 16] };
    if unsafe { statvfs(text(path).as_ptr(), &raw mut disk) } != 0 {
        return told(Err(Error::last_os_error()));
    }
    let sizes = [disk.all, disk.free, disk.open].map(i128::from).map(|count| count * i128::from(disk.part));
    for (at, size) in sizes.into_iter().enumerate() {
        unsafe { into.add(at).write(i64::try_from(size).unwrap_or(i64::MAX)) };
    }
    0
}
