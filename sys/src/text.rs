use crate::state::{State, Str, Text};

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_same_text(
    _state: &mut State,
    left: *const u8,
    long: usize,
    right: *const u8,
    wide: usize,
) -> bool {
    let (left, right) = (Text { start: left, long }, Text { start: right, long: wide });
    left.bytes() == right.bytes()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_float_text(state: &mut State, value: f64) -> Str {
    Str::new(state, &crate::numbers::shown(value))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_text_order(
    _state: &mut State,
    left: *const u8,
    long: usize,
    right: *const u8,
    wide: usize,
) -> i64 {
    let (left, right) = (Text { start: left, long }, Text { start: right, long: wide });
    left.bytes().cmp(right.bytes()) as i64
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_holds(
    _state: &mut State,
    whole: *const u8,
    long: usize,
    part: *const u8,
    wide: usize,
) -> bool {
    let (whole, part) = (Text { start: whole, long }, Text { start: part, long: wide });
    whole.read().contains(part.read())
}

const NAMED: [(char, &str); 4] = [('\n', "\\n"), ('\r', "\\r"), ('\t', "\\t"), ('\\', "\\\\")];

fn escaped(letter: char, quote: char, out: &mut String) {
    if let Some((_, shown)) = NAMED.iter().find(|(known, _)| *known == letter) {
        return out.push_str(shown);
    }
    if letter == quote {
        out.push('\\');
    }
    let code = u32::from(letter);
    match code {
        _ if is_printable(letter) => out.push(letter),
        0..0x100 => out.push_str(&format!("\\x{code:02x}")),
        0x100..0x1_0000 => out.push_str(&format!("\\u{code:04x}")),
        _ => out.push_str(&format!("\\U{code:08x}")),
    }
}

fn is_printable(letter: char) -> bool {
    if letter.is_ascii() {
        return !letter.is_control();
    }
    !format!("a{letter}").escape_debug().any(|shown| shown == '\\')
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_quoted_text(state: &mut State, start: *const u8, long: usize) -> Str {
    let text = Text { start, long };
    let text = text.read();
    let quote = if text.contains('\'') && !text.contains('"') { '"' } else { '\'' };
    let mut out = String::from(quote);
    text.chars().for_each(|letter| escaped(letter, quote, &mut out));
    out.push(quote);
    Str::new(state, &out)
}
