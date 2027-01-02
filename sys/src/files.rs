use std::ffi::c_int;
use std::fs::{File, OpenOptions};
use std::io::{Error, ErrorKind, IsTerminal, Read, Result, Seek, SeekFrom, Write};
use std::mem::ManuallyDrop;
use std::os::fd::{FromRawFd, IntoRawFd};

use crate::interrupts::stops;
use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

const IS_FOLDER: c_int = 21;
const KINDS: [(ErrorKind, i64); 12] = [
    (ErrorKind::NotFound, 1),
    (ErrorKind::PermissionDenied, 2),
    (ErrorKind::AlreadyExists, 3),
    (ErrorKind::IsADirectory, 4),
    (ErrorKind::NotADirectory, 5),
    (ErrorKind::Interrupted, 6),
    (ErrorKind::BrokenPipe, 7),
    (ErrorKind::WouldBlock, 8),
    (ErrorKind::ConnectionAborted, 9),
    (ErrorKind::ConnectionRefused, 10),
    (ErrorKind::ConnectionReset, 11),
    (ErrorKind::TimedOut, 12),
];
const NO_CHILD: i64 = 10;
const NO_PROCESS: i64 = 3;

pub(crate) fn lent(number: i64) -> ManuallyDrop<File> {
    ManuallyDrop::new(unsafe {
        File::from_raw_fd(c_int::try_from(number).ok().filter(|file| *file >= 0).unwrap_or(c_int::MAX))
    })
}

pub(crate) fn told(done: Result<i64>) -> i64 {
    done.unwrap_or_else(|error| -i64::from(error.raw_os_error().unwrap_or(5)))
}

fn again(mut work: impl FnMut() -> Result<usize>) -> i64 {
    loop {
        match work() {
            Err(error) if !stops(&error) => {}
            done => return told(done.map(signed)),
        }
    }
}

fn is_file(file: &File) -> Result<()> {
    if file.metadata()?.is_dir() { Err(Error::from_raw_os_error(IS_FOLDER)) } else { Ok(()) }
}

fn opened(path: &str, how: &str) -> Result<i64> {
    let has = |letter: char| how.contains(letter);
    let changes = has('+') || !has('r');
    let mut options = OpenOptions::new();
    options.read(has('r') || has('+')).write(changes && !has('a')).append(has('a'));
    options.truncate(has('w')).create(has('w') || has('a')).create_new(has('x'));
    let file = options.open(path)?;
    is_file(&file)?;
    Ok(i64::from(file.into_raw_fd()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_open(_state: &mut State, path: Text, how: Text) -> i64 {
    told(opened(path.read(), how.read()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_check(_state: &mut State, file: i64) -> i64 {
    told(is_file(&lent(file)).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_read(_state: &mut State, file: i64, into: Text, at: i64, room: i64) -> i64 {
    let room = unsafe {
        let start = into.start.cast_mut().add(size(at));
        start.write_bytes(0, size(room));
        std::slice::from_raw_parts_mut(start, size(room))
    };
    let mut file = lent(file);
    again(|| file.read(room))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_write(_state: &mut State, file: i64, from: Text, at: i64, count: i64) -> i64 {
    let part = unsafe { std::slice::from_raw_parts(from.start.add(size(at)), size(count)) };
    let mut file = lent(file);
    again(|| file.write(part))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_seek(_state: &mut State, file: i64, by: i64, from: i64) -> i64 {
    let to = match from {
        0 => u64::try_from(by).map(SeekFrom::Start).map_err(|_| Error::from_raw_os_error(22)),
        1 => Ok(SeekFrom::Current(by)),
        _ => Ok(SeekFrom::End(by)),
    };
    told(to.and_then(|to| lent(file).seek(to)).map(|at| i64::try_from(at).unwrap_or(i64::MAX)))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_rest(_state: &mut State, file: i64) -> i64 {
    let mut file = lent(file);
    let rest = file.metadata().and_then(|known| Ok(known.len().saturating_sub(file.stream_position()?)));
    rest.map_or(0, |rest| i64::try_from(rest).unwrap_or(0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_truncate(_state: &mut State, file: i64, long: i64) -> i64 {
    let long = u64::try_from(long).map_err(|_| Error::from_raw_os_error(22));
    told(long.and_then(|long| lent(file).set_len(long)).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_close(_state: &mut State, file: i64) -> i64 {
    unsafe extern "C" {
        fn close(file: c_int) -> c_int;
    }
    let done = unsafe { close(c_int::try_from(file).unwrap_or(-1)) };
    told(if done < 0 { Err(Error::last_os_error()) } else { Ok(0) })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_is_terminal(_state: &mut State, file: i64) -> bool {
    lent(file).is_terminal()
}

fn known(code: i64) -> Error {
    Error::from_raw_os_error(c_int::try_from(code).unwrap_or(0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_os_error_text(state: &mut State, code: i64) -> Str {
    let whole = known(code).to_string();
    let text = whole.rfind(" (os error").map_or(whole.as_str(), |end| &whole[..end]);
    Str::new(state, text)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_os_error_kind(_state: &mut State, code: i64) -> i64 {
    match code {
        NO_CHILD => 13,
        NO_PROCESS => 14,
        _ => {
            let kind = known(code).kind();
            KINDS.iter().find(|(known, _)| *known == kind).map_or(0, |(_, number)| *number)
        }
    }
}
