use std::ffi::CStr;
use std::io::{Read, Write};

use crate::interrupts::stops;
use crate::start::measure;
use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

const ROOM: usize = 8192;

#[derive(Default)]
pub(crate) struct Ahead {
    held: Vec<u8>,
    at: usize,
    failed: i64,
}

impl Ahead {
    fn is_left(&self) -> bool {
        self.at < self.held.len()
    }

    pub(crate) fn given(&mut self, part: &[u8]) {
        self.held.clear();
        self.held.extend_from_slice(part);
        self.at = 0;
    }

    fn back(&mut self, part: &[u8]) {
        let at = self.at;
        if part.len() <= at && self.held[at - part.len()..at] == *part {
            self.at -= part.len();
            return;
        }
        self.held.splice(..at, part.iter().copied());
        self.at = 0;
    }
}

pub(crate) fn ahead(state: &mut State) -> &mut Ahead {
    if state.ahead.is_null() {
        state.ahead = Box::into_raw(Box::default());
    }
    unsafe { &mut *state.ahead }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_stdin_ask(state: *mut State) -> bool {
    if ahead(unsafe { &mut *state }).is_left() {
        return false;
    }
    if let Some(reader) = unsafe { (*state).reader } {
        let raised = unsafe { reader(state) };
        measure(unsafe { &mut *state });
        return raised;
    }
    let mut room = [0; ROOM];
    let (count, failed) = loop {
        match std::io::stdin().lock().read(&mut room) {
            Ok(count) => break (count, 0),
            Err(error) if !stops(&error) => {}
            Err(error) => break (0, i64::from(error.raw_os_error().unwrap_or(5))),
        }
    };
    let ahead = ahead(unsafe { &mut *state });
    ahead.given(&room[..count]);
    ahead.failed = failed;
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_stdin_take(state: &mut State, into: Text, most: i64) -> i64 {
    let ahead = ahead(state);
    if ahead.failed != 0 {
        return -std::mem::take(&mut ahead.failed);
    }
    let rest = &ahead.held[ahead.at..];
    let line = rest.iter().position(|byte| *byte == b'\n').map_or(rest.len(), |at| at + 1);
    let count = line.min(size(most));
    unsafe { into.start.cast_mut().copy_from_nonoverlapping(rest.as_ptr(), count) };
    ahead.at += count;
    signed(count)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_stdin_back(state: &mut State, from: Text, at: i64, count: i64) -> bool {
    ahead(state).back(unsafe { std::slice::from_raw_parts(from.start.add(size(at)), size(count)) });
    false
}

pub(crate) fn told(state: *mut State, text: Text) -> bool {
    if let Some(teller) = unsafe { (*state).teller } {
        let raised = unsafe { teller(state, text) };
        measure(unsafe { &mut *state });
        return raised;
    }
    let _ = std::io::stderr().write_all(text.bytes());
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_stdout_by_line(state: &mut State, is_on: bool) -> bool {
    state.is_terminal = is_on;
    false
}

fn args(state: &State) -> Vec<String> {
    if let Some(args) = state.args {
        return args();
    }
    let (count, args) = state.given;
    let text = |at| unsafe { CStr::from_ptr(*args.add(at)) }.to_string_lossy().into_owned();
    (0..count).map(text).collect()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_args_count(state: &mut State) -> i64 {
    signed(args(state).len())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_args_at(state: &mut State, at: i64) -> Str {
    let text = args(state).into_iter().nth(size(at)).unwrap_or_default();
    Str::new(state, &text)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_platform_name(state: &mut State) -> Str {
    Str::new(state, if cfg!(target_os = "macos") { "darwin" } else { std::env::consts::OS })
}
