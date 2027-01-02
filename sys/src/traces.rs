use crate::state::{Place, State, Str, Text};

const WORD: usize = size_of::<usize>();

pub(crate) fn frames(passed: usize, places: &[*const Place]) -> String {
    let mut out = String::new();
    let kept = passed.min(places.len());
    if passed > kept {
        out.push_str(&format!("  [{} calls before these are left out]\n", passed - kept));
    }
    for place in places[..kept].iter().rev() {
        let place = unsafe { &**place };
        let (file, func) = (place.file.read(), place.func.read());
        out.push_str(&format!("  File \"{file}\", line {}, in {func}\n", place.line));
    }
    out
}

pub(crate) fn keep(state: &mut State) {
    let kept = state.passed.min(state.places.len());
    let mut held = state.passed.to_ne_bytes().to_vec();
    held.extend(state.places[..kept].iter().flat_map(|place| place.addr().to_ne_bytes()));
    let made = Str::held(state, &held);
    let mut error = state.error;
    if let Some(trace) = error.trace() {
        std::mem::replace(trace, made).drop(state);
    }
}

fn read(held: &[u8]) -> (usize, Vec<*const Place>) {
    let mut words = held.chunks_exact(WORD).map(|word| word.try_into().map_or(0, usize::from_ne_bytes));
    let passed = words.next().unwrap_or(0);
    (passed, words.map(std::ptr::with_exposed_provenance).collect())
}

pub(crate) fn restore(state: &mut State) {
    let mut error = state.error;
    let Some(trace) = error.trace().filter(|trace| trace.long > 0) else { return };
    let (passed, places) = read(trace.text().bytes());
    state.passed = passed;
    for (slot, place) in state.places.iter_mut().zip(places) {
        *slot = place;
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_keeps_traces(state: &mut State) -> bool {
    state.keeps_traces = true;
    true
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_trace_text(state: &mut State, trace: Text) -> Str {
    let (passed, places) = read(trace.bytes());
    Str::new(state, &frames(passed, &places))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_place_func(state: &mut State, place: *const Place) -> Str {
    let func = unsafe { place.as_ref() }.map_or("", |place| place.func.read());
    Str::new(state, func.rsplit('.').next().unwrap_or(func))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_thread_number(state: &mut State) -> i64 {
    i64::try_from(state.thread).unwrap_or(0)
}
