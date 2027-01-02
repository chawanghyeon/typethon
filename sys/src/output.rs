use std::io::{ErrorKind, Write};

use crate::sinks::{now, put_to};
use crate::start::{end_by_pipe, measure};
use crate::state::{State, Text};

fn put(state: *mut State, text: &[u8]) -> bool {
    match now(unsafe { &*state }, 1) {
        0 => put_past(state, text),
        number => put_to(state, (1, number), Text { start: text.as_ptr(), long: text.len() }),
    }
}

pub(crate) fn put_past(state: *mut State, text: &[u8]) -> bool {
    if let Some(writer) = unsafe { (*state).writer } {
        let raised = unsafe { writer(state, Text { start: text.as_ptr(), long: text.len() }) };
        measure(unsafe { &mut *state });
        return raised;
    }
    held(unsafe { &mut *state }, text);
    false
}

fn held(state: &mut State, text: &[u8]) {
    if state.used + text.len() > state.held.len() {
        flush(state);
    }
    match state.held.get_mut(state.used..state.used + text.len()) {
        Some(room) => {
            room.copy_from_slice(text);
            state.used += text.len();
        }
        None => sent(state, text),
    }
    if state.is_terminal && text.contains(&b'\n') {
        flush(state);
    }
}

fn sent(state: &mut State, text: &[u8]) {
    let mut out = std::io::stdout().lock();
    let done = out.write_all(text).and_then(|()| out.flush());
    if done.as_ref().is_err_and(|error| error.kind() == ErrorKind::BrokenPipe) {
        end_by_pipe();
    }
    state.failed |= done.is_err();
}

pub(crate) fn flush(state: &mut State) {
    let used = std::mem::take(&mut state.used);
    if used > 0 {
        let held = state.held;
        sent(state, &held[..used]);
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_write_int(state: *mut State, value: i64) -> bool {
    let mut room = [0_u8; 20];
    let mut at = room.len();
    let mut left = value.unsigned_abs();
    loop {
        at -= 1;
        room[at] = b'0' + (left % 10) as u8;
        left /= 10;
        if left == 0 {
            break;
        }
    }
    if value < 0 {
        at -= 1;
        room[at] = b'-';
    }
    put(state, &room[at..])
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_write_float(state: *mut State, value: f64) -> bool {
    put(state, crate::numbers::shown(value).bytes())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_write_bool(state: *mut State, value: bool) -> bool {
    put(state, if value { b"True" } else { b"False" })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_write_str(state: *mut State, start: *const u8, long: usize) -> bool {
    let text = Text { start, long };
    put(state, text.read().as_bytes())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_flush_output(state: *mut State) -> bool {
    if let Some(flusher) = unsafe { (*state).flusher } {
        let raised = unsafe { flusher() };
        measure(unsafe { &mut *state });
        return raised;
    }
    flush(unsafe { &mut *state });
    false
}
