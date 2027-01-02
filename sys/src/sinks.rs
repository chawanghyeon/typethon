use crate::output::put_past;
use crate::state::{State, Str, Text};
use crate::streams::told;
use crate::strings::{signed, size};

#[derive(Default)]
pub(crate) struct Sink {
    text: Vec<u8>,
    holders: i64,
    is_shut: bool,
    is_missed: bool,
}

#[derive(Default)]
pub(crate) struct Sinks {
    all: Vec<Sink>,
    now: [i64; 3],
}

fn sinks(state: &mut State) -> &mut Sinks {
    if state.sinks.is_null() {
        state.sinks = Box::into_raw(Box::default());
    }
    unsafe { &mut *state.sinks }
}

fn sink(state: &mut State, number: i64) -> Option<&mut Sink> {
    if state.sinks.is_null() || number <= 0 {
        return None;
    }
    sinks(state).all.get_mut(size(number) - 1)
}

pub(crate) fn now(state: &State, stream: i64) -> i64 {
    unsafe { state.sinks.as_ref() }.map_or(0, |sinks| sinks.now[size(stream)])
}

fn kept(state: &mut State, number: i64, text: &[u8]) {
    let Some(sink) = sink(state, number) else { return };
    if sink.is_shut {
        sink.is_missed = true;
    } else {
        sink.text.extend_from_slice(text);
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_new(state: &mut State) -> i64 {
    let all = &mut sinks(state).all;
    let at = all.iter().position(|sink| sink.holders == 0).unwrap_or(all.len());
    if at == all.len() {
        all.push(Sink::default());
    }
    all[at] = Sink { holders: 1, ..Sink::default() };
    signed(at + 1)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_hold(state: &mut State, number: i64, by: i64) -> bool {
    if let Some(sink) = sink(state, number) {
        sink.holders += by;
        if sink.holders == 0 {
            sink.text = Vec::new();
        }
    }
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_now(state: &mut State, stream: i64) -> i64 {
    now(state, stream)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_put(state: &mut State, stream: i64, number: i64) -> bool {
    sinks(state).now[size(stream)] = number;
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_size(state: &mut State, number: i64) -> i64 {
    sink(state, number).map_or(0, |sink| signed(sink.text.len()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_seen(state: &mut State, number: i64) -> Str {
    let text = sink(state, number).map(|sink| String::from_utf8_lossy(&sink.text).into_owned());
    Str::new(state, &text.unwrap_or_default())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_clear(state: &mut State, number: i64, is_shut: bool) -> bool {
    if let Some(sink) = sink(state, number) {
        sink.text.clear();
        sink.is_shut |= is_shut;
    }
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sink_missed(state: &mut State, number: i64) -> bool {
    sink(state, number).is_some_and(|sink| std::mem::take(&mut sink.is_missed))
}

pub(crate) fn put_to(state: *mut State, (stream, number): (i64, i64), text: Text) -> bool {
    if number > 0 {
        kept(unsafe { &mut *state }, number, text.bytes());
        return false;
    }
    let stream = if number < 0 { -number } else { stream };
    if stream == 2 { told(state, text) } else { put_past(state, text.bytes()) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_stream_write(state: *mut State, stream: i64, number: i64, text: Text) -> bool {
    put_to(state, (stream, number), text)
}
