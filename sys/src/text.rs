use crate::state::{State, Text};

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_same_text(
    _state: &mut State,
    left: *const u8,
    long: usize,
    right: *const u8,
    wide: usize,
) -> bool {
    let (left, right) = (Text { start: left, long }, Text { start: right, long: wide });
    left.read() == right.read()
}
