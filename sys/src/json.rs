use crate::copy::copy;
use crate::state::{State, Str, Text};
use crate::strings::{signed, size};

const ONES: u64 = u64::from_ne_bytes([1; 8]);
const HIGH: u64 = ONES << 7;

const fn is_plain(byte: u8) -> bool {
    byte >= b' ' && byte != b'"' && byte != b'\\'
}

const fn holds_zero(word: u64) -> u64 {
    word.wrapping_sub(ONES) & !word & HIGH
}

const fn special(word: u64) -> bool {
    let is_control = word.wrapping_sub(ONES * 0x20) & !word & HIGH;
    is_control | holds_zero(word ^ (ONES * 0x22)) | holds_zero(word ^ (ONES * 0x5c)) != 0
}

fn plain_until(bytes: &[u8]) -> usize {
    let mut at = 0;
    while let Some(eight) = bytes.get(at..).and_then(|rest| rest.first_chunk::<8>()) {
        if special(u64::from_ne_bytes(*eight)) {
            break;
        }
        at += 8;
    }
    let rest = bytes[at..].iter().position(|byte| !is_plain(*byte));
    rest.map_or(bytes.len(), |more| at + more)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_json_put_text(_: &mut State, into: Text, at: i64, text: Text) -> i64 {
    let bytes = text.bytes();
    if !text.is_ascii() || plain_until(bytes) < bytes.len() || bytes.contains(&0x7f) {
        return -1;
    }
    let start = into.start.wrapping_add(size(at)).cast_mut();
    unsafe {
        start.write(b'"');
        copy(start.add(1), bytes);
        start.add(1 + bytes.len()).write(b'"');
    }
    signed(bytes.len() + 2)
}

fn put_letter(letter: char, is_ascii: bool, out: &mut String) {
    let short = match letter {
        '"' => "\\\"",
        '\\' => "\\\\",
        '\n' => "\\n",
        '\r' => "\\r",
        '\t' => "\\t",
        '\u{c}' => "\\f",
        '\u{8}' => "\\b",
        _ => "",
    };
    if !short.is_empty() {
        return out.push_str(short);
    }
    if letter >= ' ' && (!is_ascii || letter < '\u{7f}') {
        return out.push(letter);
    }
    for unit in letter.encode_utf16(&mut [0; 2]) {
        out.push_str(&format!("\\u{unit:04x}"));
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_json_quoted(state: &mut State, text: Text, is_ascii: bool) -> Str {
    let mut out = String::with_capacity(text.long + 16);
    out.push('"');
    for letter in text.read().chars() {
        put_letter(letter, is_ascii, &mut out);
    }
    out.push('"');
    Str::new(state, &out)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_json_text_end(_: &mut State, text: Text, start: i64) -> i64 {
    let bytes = text.bytes();
    let end = size(start) + plain_until(&bytes[size(start)..]);
    if bytes.get(end) == Some(&b'"') { signed(end) } else { -1 }
}

#[derive(Clone, Copy)]
enum Bad {
    Open = 1,
    Control = 2,
    Escape = 3,
    Code = 4,
    Half = 5,
}

fn four_digits(bytes: &[u8]) -> Option<u32> {
    let four = bytes.get(..4).filter(|four| four.iter().all(u8::is_ascii_hexdigit))?;
    u32::from_str_radix(std::str::from_utf8(four).ok()?, 16).ok()
}

fn code_read(bytes: &[u8], at: usize) -> Result<(char, usize), (usize, Bad)> {
    let first = four_digits(&bytes[at..]).ok_or((at - 1, Bad::Code))?;
    if let Some(letter) = char::from_u32(first) {
        return Ok((letter, at + 4));
    }
    let more = bytes[at + 4..].strip_prefix(b"\\u").and_then(four_digits);
    let low = more.filter(|low| first < 0xdc00 && (0xdc00..0xe000).contains(low));
    let whole = low.and_then(|low| char::from_u32(0x1_0000 + ((first - 0xd800) << 10) + (low - 0xdc00)));
    whole.map(|letter| (letter, at + 10)).ok_or((at - 2, Bad::Half))
}

fn escape_read(bytes: &[u8], at: usize) -> Result<(char, usize), (usize, Bad)> {
    let letter = match bytes.get(at + 1) {
        None => return Err((0, Bad::Open)),
        Some(b'u') => return code_read(bytes, at + 2),
        Some(b'n') => '\n',
        Some(b't') => '\t',
        Some(b'r') => '\r',
        Some(b'b') => '\u{8}',
        Some(b'f') => '\u{c}',
        Some(known @ (b'"' | b'\\' | b'/')) => char::from(*known),
        Some(_) => return Err((at, Bad::Escape)),
    };
    Ok((letter, at + 2))
}

fn text_read(bytes: &[u8], start: usize, out: &mut Vec<u8>) -> Result<usize, (usize, Bad)> {
    let mut at = start;
    loop {
        let end = at + plain_until(&bytes[at..]);
        out.extend_from_slice(&bytes[at..end]);
        at = match bytes.get(end) {
            None => return Err((start - 1, Bad::Open)),
            Some(b'"') => return Ok(end),
            Some(b'\\') => {
                let (letter, after) = escape_read(bytes, end)
                    .map_err(|(at, bad)| (if matches!(bad, Bad::Open) { start - 1 } else { at }, bad))?;
                out.extend_from_slice(letter.encode_utf8(&mut [0; 4]).as_bytes());
                after
            }
            Some(_) => return Err((end, Bad::Control)),
        };
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_json_text_state(_: &mut State, text: Text, start: i64) -> i64 {
    match text_read(text.bytes(), size(start), &mut Vec::new()) {
        Ok(end) => signed(end),
        Err((at, bad)) => -(signed(at) * 8 + bad as i64),
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_json_text_read(state: &mut State, text: Text, start: i64) -> Str {
    let mut out = Vec::new();
    let _ = text_read(text.bytes(), size(start), &mut out);
    Str::new(state, &String::from_utf8_lossy(&out))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_json_float(_: &mut State, text: Text, start: i64, stop: i64) -> f64 {
    text.read()[size(start)..size(stop)].parse().unwrap_or(0.0)
}
