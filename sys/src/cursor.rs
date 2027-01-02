use crate::state::{State, Text};

const STEP: usize = 32;
const LONG: usize = 1024;

pub(crate) struct Cursor {
    pub(crate) start: *const u8,
    letter: usize,
    byte: usize,
}

const fn leads(byte: u8) -> bool {
    byte & 0xc0 != 0x80
}

fn leading(bytes: &[u8]) -> usize {
    let (wide, rest) = bytes.as_chunks::<STEP>();
    let in_one = |one: &[u8; STEP]| one.iter().map(|byte| u8::from(leads(*byte))).sum::<u8>();
    wide.iter().map(|one| usize::from(in_one(one))).sum::<usize>()
        + rest.iter().filter(|byte| leads(**byte)).count()
}

fn after(bytes: &[u8], letters: usize) -> usize {
    let (mut left, mut at) = (letters, 0);
    while let Some(one) = bytes.get(at..at + STEP) {
        let found = leading(one);
        if found > left {
            break;
        }
        left -= found;
        at += STEP;
    }
    let spots = bytes[at..].iter().enumerate().filter(|(_, byte)| leads(**byte));
    spots.map(|(spot, _)| at + spot).nth(left).unwrap_or(bytes.len())
}

fn before(bytes: &[u8], letters: usize) -> usize {
    let (mut left, mut end) = (letters, bytes.len());
    while let Some(start) = end.checked_sub(STEP) {
        let found = leading(&bytes[start..end]);
        if found >= left {
            break;
        }
        left -= found;
        end = start;
    }
    if left == 0 {
        return end;
    }
    let spots = bytes[..end].iter().enumerate().rev().filter(|(_, byte)| leads(**byte));
    spots.map(|(spot, _)| spot).nth(left - 1).unwrap_or(0)
}

fn known(state: &State, text: Text) -> (usize, usize) {
    let cursor = &state.heap.cursor;
    if text.long > LONG && cursor.start == text.start { (cursor.letter, cursor.byte) } else { (0, 0) }
}

fn keep(state: &mut State, text: Text, (letter, byte): (usize, usize)) {
    if text.long > LONG {
        state.heap.cursor = Cursor { start: text.start, letter, byte };
    }
}

pub(crate) fn byte_of(state: &mut State, text: Text, letter: usize) -> usize {
    if text.is_ascii() {
        return letter.min(text.long);
    }
    if letter >= text.letters() {
        return text.long;
    }
    let (bytes, (last, at)) = (text.bytes(), known(state, text));
    let byte = if letter >= last {
        at + after(&bytes[at..], letter - last)
    } else if letter < last / 2 {
        after(bytes, letter)
    } else {
        before(&bytes[..at], last - letter)
    };
    keep(state, text, (letter, byte));
    byte
}

pub(crate) fn letters_before(state: &mut State, text: Text, byte: usize) -> usize {
    if text.is_ascii() {
        return byte;
    }
    let (bytes, (last, at)) = (text.bytes(), known(state, text));
    let letter = if byte >= at {
        last + leading(&bytes[at..byte])
    } else if byte < at / 2 {
        leading(&bytes[..byte])
    } else {
        last - leading(&bytes[byte..at])
    };
    keep(state, text, (letter, byte));
    letter
}
