use std::ffi::{OsStr, c_int, c_short};
use std::io::{Error, ErrorKind, PipeReader, PipeWriter, Result};
use std::os::fd::{AsRawFd, IntoRawFd, OwnedFd};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::process::CommandExt;
use std::process::{Command, Stdio};

use crate::files::{lent, told};
use crate::processes::{parts, settings, small};
use crate::state::{State, Text};

const PIPE: i64 = -1;
const OUTPUT: i64 = -2;
const NOWHERE: i64 = -3;
const HAS_PAIRS: i64 = 1;
const HAS_FOLDER: i64 = 2;
const HAS_SESSION: i64 = 4;
const HAS_GROUP: i64 = 8;
const AT_ONCE: c_int = 1;
const SET_FLAGS: c_int = 4;
const GET_FLAGS: c_int = 3;
const UNBLOCKED: c_int = if cfg!(target_os = "macos") { 4 } else { 2048 };
const READS: c_short = 1;
const WRITES: c_short = 4;

#[cfg(target_os = "macos")]
type Count = u32;
#[cfg(not(target_os = "macos"))]
type Count = u64;

#[repr(C)]
struct Watched {
    file: c_int,
    wanted: c_short,
    found: c_short,
}

unsafe extern "C" {
    fn setsid() -> c_int;
    fn waitpid(of: c_int, status: *mut c_int, how: c_int) -> c_int;
    fn poll(files: *mut Watched, count: Count, millis: c_int) -> c_int;
    fn fcntl(file: c_int, what: c_int, ...) -> c_int;
}

struct Plan<'t> {
    given: &'t [i64],
    ends: [i64; 3],
    is_ready: bool,
}

fn shared(file: i64) -> Result<OwnedFd> {
    Ok(lent(file).try_clone()?.into())
}

impl Plan<'_> {
    fn has(&self, flag: i64) -> bool {
        self.given[3] & flag != 0
    }

    fn keeps(&mut self, at: usize, end: impl IntoRawFd) {
        self.ends[at] = i64::from(end.into_raw_fd());
    }

    fn source(&mut self) -> Result<Stdio> {
        match self.given[0] {
            PIPE => {
                let (from, to): (PipeReader, PipeWriter) = std::io::pipe()?;
                self.keeps(0, to);
                Ok(from.into())
            }
            NOWHERE => Ok(Stdio::null()),
            file if file >= 0 => shared(file).map(Stdio::from),
            _ => Ok(Stdio::inherit()),
        }
    }

    fn target(&mut self, at: usize) -> Result<Option<OwnedFd>> {
        match self.given[at] {
            PIPE => {
                let (from, to) = std::io::pipe()?;
                self.keeps(at, from);
                Ok(Some(to.into()))
            }
            NOWHERE => Ok(Some(std::fs::OpenOptions::new().write(true).open("/dev/null")?.into())),
            file if file >= 0 => shared(file).map(Some),
            _ => Ok(None),
        }
    }

    fn targets(&mut self, command: &mut Command) -> Result<()> {
        let out = self.target(1)?;
        let errors = match (self.given[2], &out) {
            (OUTPUT, Some(out)) => Some(out.try_clone()?),
            (OUTPUT, None) => Some(shared(1)?),
            _ => self.target(2)?,
        };
        if let Some(out) = out {
            command.stdout(out);
        }
        if let Some(errors) = errors {
            command.stderr(errors);
        }
        Ok(())
    }

    fn start(&mut self, words: Text, pairs: Text, folder: Text) -> Result<i64> {
        let mut words = parts(words.bytes());
        let mut command = Command::new(words.next().unwrap_or_default());
        command.arg0(words.next().unwrap_or_default()).args(words);
        if self.has(HAS_PAIRS) {
            command.env_clear().envs(settings(pairs));
        }
        if self.has(HAS_FOLDER) {
            command.current_dir(OsStr::from_bytes(folder.bytes()));
        }
        if self.has(HAS_GROUP) {
            command.process_group(small(self.given[4]));
        }
        if self.has(HAS_SESSION) {
            unsafe {
                command.pre_exec(|| if setsid() < 0 { Err(Error::last_os_error()) } else { Ok(()) });
            }
        }
        command.stdin(self.source()?);
        self.targets(&mut command)?;
        self.is_ready = true;
        command.spawn().map(|child| i64::from(child.id()))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_child_start(
    _state: &mut State,
    words: Text,
    pairs: Text,
    folder: Text,
    plan: *mut i64,
) -> i64 {
    let given = unsafe { std::slice::from_raw_parts(plan, 5) }.to_vec();
    let mut asked = Plan { given: &given, ends: [-1; 3], is_ready: false };
    let started = asked.start(words, pairs, folder);
    if started.is_err() {
        for end in asked.ends.iter_mut().filter(|end| **end >= 0) {
            drop(std::mem::ManuallyDrop::into_inner(lent(*end)));
            *end = -1;
        }
    }
    unsafe {
        plan.copy_from_nonoverlapping(asked.ends.as_ptr(), 3);
        plan.add(3).write(i64::from(asked.is_ready));
    }
    told(started)
}

pub(crate) fn again(mut work: impl FnMut() -> c_int) -> i64 {
    loop {
        let found = work();
        let error = Error::last_os_error();
        if found >= 0 || error.kind() != ErrorKind::Interrupted {
            return if found < 0 { told(Err(error)) } else { i64::from(found) };
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_child_wait(_state: &mut State, of: i64, blocks: bool, into: *mut i64) -> i64 {
    let mut status: c_int = 0;
    let found = again(|| unsafe { waitpid(small(of), &raw mut status, if blocks { 0 } else { AT_ONCE }) });
    unsafe { into.write(i64::from(status.cast_unsigned())) };
    found
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_files_ready(_state: &mut State, into: *mut i64, count: i64, millis: i64) -> i64 {
    let asked = unsafe { std::slice::from_raw_parts_mut(into, crate::strings::size(count)) };
    let watch = |pair: &[i64]| Watched {
        file: small(pair[0]),
        wanted: if pair[1] == 1 { READS } else { WRITES },
        found: 0,
    };
    let mut files: Vec<Watched> = asked.chunks_exact(2).map(watch).collect();
    let many = files.len() as Count;
    let found = again(|| unsafe { poll(files.as_mut_ptr(), many, small(millis)) });
    for (pair, file) in asked.chunks_exact_mut(2).zip(&files) {
        pair[1] = i64::from(file.found != 0);
    }
    found
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_blocks(_state: &mut State, file: i64, blocks: bool) -> i64 {
    let file = lent(file).as_raw_fd();
    again(|| unsafe {
        let now = fcntl(file, GET_FLAGS);
        let wanted = if blocks { now & !UNBLOCKED } else { now | UNBLOCKED };
        if now < 0 { now } else { fcntl(file, SET_FLAGS, wanted) }
    })
}
