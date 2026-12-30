use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

fn placed(at: i64, long: i64) -> i64 {
    if at < 0 { (at + long).max(0) } else { at }
}

fn part(whole: &[u8], start: i64, stop: i64) -> Option<(usize, &[u8])> {
    let long = signed(whole.len());
    let (start, stop) = (size(placed(start, long)), size(placed(stop, long).min(long)));
    whole.get(start..stop).map(|inside| (start, inside))
}

fn next(whole: &[u8], wanted: &[u8]) -> Option<usize> {
    match wanted {
        [] => Some(0),
        [first, rest @ ..] => {
            let last = whole.len().checked_sub(rest.len())?;
            let mut from = 0;
            while let Some(at) = whole[from..last].iter().position(|byte| byte == first) {
                from += at + 1;
                if whole[from..].starts_with(rest) {
                    return Some(from - 1);
                }
            }
            None
        }
    }
}

fn previous(whole: &[u8], wanted: &[u8]) -> Option<usize> {
    let last = whole.len().checked_sub(wanted.len())?;
    (0..=last).rev().find(|at| whole[*at..].starts_with(wanted))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_first(
    _state: &mut State,
    whole: Text,
    wanted: Text,
    start: i64,
    stop: i64,
) -> i64 {
    let found = part(whole.bytes(), start, stop)
        .and_then(|(first, inside)| next(inside, wanted.bytes()).map(|at| first + at));
    found.map_or(-1, signed)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_last(
    _state: &mut State,
    whole: Text,
    wanted: Text,
    start: i64,
    stop: i64,
) -> i64 {
    let found = part(whole.bytes(), start, stop)
        .and_then(|(first, inside)| previous(inside, wanted.bytes()).map(|at| first + at));
    found.map_or(-1, signed)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_count(_state: &mut State, whole: Text, wanted: Text) -> i64 {
    let (mut whole, wanted) = (whole.bytes(), wanted.bytes());
    if wanted.is_empty() {
        return signed(whole.len() + 1);
    }
    let mut count = 0;
    while let Some(at) = next(whole, wanted) {
        count += 1;
        whole = &whole[at + wanted.len()..];
    }
    count
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_cut(state: &mut State, whole: Text, start: i64, count: i64, step: i64) -> Str {
    let whole = whole.bytes();
    if step == 1 {
        let first = size(start).min(whole.len());
        return Str::held(state, &whole[first..(first + size(count)).min(whole.len())]);
    }
    let picked = (0..count).filter_map(|at| whole.get(size(start + at * step)).copied());
    Str::held(state, &picked.collect::<Vec<u8>>())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_replaced(
    state: &mut State,
    whole: Text,
    old: Text,
    count: i64,
    new: Text,
) -> Str {
    let (mut whole, old, new) = (whole.bytes(), old.bytes(), new.bytes());
    let mut left = if count < 0 { usize::MAX } else { size(count) };
    let mut out = Vec::with_capacity(whole.len());
    while left > 0 {
        let Some(at) = next(whole, old) else {
            break;
        };
        out.extend_from_slice(&whole[..at]);
        out.extend_from_slice(new);
        left -= 1;
        whole = &whole[at + old.len()..];
        if old.is_empty() {
            let Some((first, rest)) = whole.split_first() else {
                break;
            };
            out.push(*first);
            whole = rest;
        }
    }
    out.extend_from_slice(whole);
    Str::held(state, &out)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_stripped(state: &mut State, whole: Text, among: Text, how: i64) -> Str {
    let (whole, among) = (whole.bytes(), among.bytes());
    let stays = |byte: &u8| !among.contains(byte);
    let first = if how & 1 == 0 { Some(0) } else { whole.iter().position(stays) };
    let last = if how & 2 == 0 { Some(whole.len()) } else { whole.iter().rposition(stays).map(|at| at + 1) };
    match (first, last) {
        (Some(first), Some(last)) => Str::held(state, &whole[first..last]),
        _ => Str::held(state, &[]),
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_quoted(state: &mut State, whole: Text) -> Str {
    let whole = whole.bytes();
    let quote = if whole.contains(&b'\'') && !whole.contains(&b'"') { b'"' } else { b'\'' };
    let mut out = String::from("b");
    out.push(char::from(quote));
    for byte in whole {
        match byte {
            b'\n' => out.push_str("\\n"),
            b'\r' => out.push_str("\\r"),
            b'\t' => out.push_str("\\t"),
            b'\\' => out.push_str("\\\\"),
            _ if *byte == quote => out.extend(['\\', char::from(quote)]),
            b' '..=b'~' => out.push(char::from(*byte)),
            _ => out.push_str(&format!("\\x{byte:02x}")),
        }
    }
    out.push(char::from(quote));
    Str::new(state, &out)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_text(state: &mut State, whole: Text, start: i64, stop: i64) -> Str {
    let part = whole.bytes().get(size(start)..size(stop)).unwrap_or_default();
    Str::new(state, &String::from_utf8_lossy(part))
}

fn tail(whole: Text, start: i64) -> Result<usize, std::str::Utf8Error> {
    let part = whole.bytes().get(size(start)..).unwrap_or_default();
    std::str::from_utf8(part).map(str::len)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_utf8_good(_state: &mut State, whole: Text, start: i64) -> i64 {
    start + signed(tail(whole, start).unwrap_or_else(|error| error.valid_up_to()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_utf8_wrong(_state: &mut State, whole: Text, start: i64) -> i64 {
    tail(whole, start).err().and_then(|error| error.error_len()).map_or(0, signed)
}

fn is_titled(whole: &[u8]) -> bool {
    let (mut follows, mut found) = (false, false);
    for byte in whole {
        if byte.is_ascii_alphabetic() && byte.is_ascii_uppercase() == follows {
            return false;
        }
        follows = byte.is_ascii_alphabetic();
        found |= follows;
    }
    found
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_bytes_is(_state: &mut State, whole: Text, how: i64) -> bool {
    let whole = whole.bytes();
    let all = |test: fn(&u8) -> bool| !whole.is_empty() && whole.iter().all(test);
    let cased =
        |has: fn(&u8) -> bool, lacks: fn(&u8) -> bool| whole.iter().any(has) && !whole.iter().any(lacks);
    match how {
        0 => all(u8::is_ascii_alphabetic),
        1 => all(u8::is_ascii_digit),
        2 => all(u8::is_ascii_alphanumeric),
        3 => all(|byte| matches!(byte, b' ' | 9..=13)),
        4 => cased(u8::is_ascii_lowercase, u8::is_ascii_uppercase),
        5 => cased(u8::is_ascii_uppercase, u8::is_ascii_lowercase),
        6 => whole.is_ascii(),
        _ => is_titled(whole),
    }
}
