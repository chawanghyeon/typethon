use crate::state::{State, Str, Text};

fn size(n: i64) -> usize {
    usize::try_from(n).unwrap_or(0)
}

fn signed(n: usize) -> i64 {
    i64::try_from(n).unwrap_or(i64::MAX)
}

fn byte_of(text: &str, letter: usize) -> usize {
    if text.is_ascii() {
        return letter.min(text.len());
    }
    text.char_indices().nth(letter).map_or(text.len(), |(at, _)| at)
}

fn letters_before(text: &str, byte: usize) -> i64 {
    signed(text[..byte].chars().count())
}

fn part(text: &str, start: i64, stop: i64) -> Option<(usize, &str)> {
    let long = signed(text.chars().count());
    let placed = |at: i64| if at < 0 { (at + long).max(0) } else { at };
    let (start, stop) = (placed(start), placed(stop).min(long));
    if start > stop {
        return None;
    }
    let (start, stop) = (byte_of(text, size(start)), byte_of(text, size(stop)));
    Some((start, &text[start..stop]))
}

fn sought(text: &str, (start, stop): (i64, i64), found: impl Fn(&str) -> Option<usize>) -> i64 {
    let at = part(text, start, stop).and_then(|(first, inside)| found(inside).map(|at| first + at));
    at.map_or(-1, |at| letters_before(text, at))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_text_hash(_state: &mut State, text: Text) -> i64 {
    let mut hash = 0x51_7c_c1_b7_27_22_0a_95_u64 ^ u64::try_from(text.long).unwrap_or(0);
    for part in text.read().as_bytes().chunks(8) {
        let mut word = [0; 8];
        word[..part.len()].copy_from_slice(part);
        hash = (hash ^ u64::from_le_bytes(word)).wrapping_mul(0x9e37_79b9_7f4a_7c15);
        hash ^= hash >> 29;
    }
    (hash ^ (hash >> 32)).cast_signed()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_float_hash(_state: &mut State, value: f64) -> i64 {
    const MOST: u64 = (1 << 61) - 1;
    if !value.is_finite() {
        return if value.is_nan() { 0 } else { 314_159_i64 * if value > 0.0 { 1 } else { -1 } };
    }
    let bits = value.to_bits();
    let power = (bits >> 52) & 0x7ff;
    let digits = (bits & ((1 << 52) - 1)) | if power == 0 { 0 } else { 1 << 52 };
    let turn = (power.max(1) + 61 * 18 - 1075) % 61;
    let turned = ((digits << turn) & MOST) | (digits >> (61 - turn));
    let hash = (turned % MOST).cast_signed();
    match if value < 0.0 { -hash } else { hash } {
        -1 => -2,
        hash => hash,
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_next_letter(_state: &mut State, text: Text, at: i64) -> i64 {
    let text = text.read().as_bytes();
    let mut next = if at < 0 { 0 } else { size(at) + 1 };
    while text.get(next).is_some_and(|byte| byte & 0xc0 == 0x80) {
        next += 1;
    }
    if next < text.len() { signed(next) } else { -1 }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_letter_at(state: &mut State, text: Text, at: i64) -> Str {
    let letter = text.read()[size(at)..].chars().next().unwrap_or('\0');
    Str::new(state, letter.encode_utf8(&mut [0; 4]))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_cut(state: &mut State, text: Text, start: i64, count: i64, step: i64) -> Str {
    let text = text.read();
    if step == 1 {
        let first = byte_of(text, size(start));
        let last = first + byte_of(&text[first..], size(count));
        return Str::new(state, &text[first..last]);
    }
    let letters: Vec<char> = text.chars().collect();
    let picked = (0..count).filter_map(|at| letters.get(size(start + at * step)));
    Str::new(state, &picked.collect::<String>())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_first(
    _state: &mut State,
    text: Text,
    wanted: Text,
    start: i64,
    stop: i64,
) -> i64 {
    sought(text.read(), (start, stop), |inside| inside.find(wanted.read()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_last(_state: &mut State, text: Text, wanted: Text, start: i64, stop: i64) -> i64 {
    sought(text.read(), (start, stop), |inside| inside.rfind(wanted.read()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_count(_state: &mut State, text: Text, wanted: Text) -> i64 {
    signed(text.read().matches(wanted.read()).count())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_byte_seek(_state: &mut State, text: Text, wanted: Text, start: i64) -> i64 {
    let found = text.read()[size(start)..].find(wanted.read());
    found.map_or(-1, |at| signed(at) + start)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_byte_cut(state: &mut State, text: Text, start: i64, stop: i64) -> Str {
    Str::new(state, &text.read()[size(start)..size(stop)])
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_stands(_state: &mut State, text: Text, wanted: Text, last: bool) -> bool {
    let (text, wanted) = (text.read(), wanted.read());
    if last { text.ends_with(wanted) } else { text.starts_with(wanted) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_replaced(state: &mut State, text: Text, old: Text, count: i64, new: Text) -> Str {
    let (text, old, new) = (text.read(), old.read(), new.read());
    let made = if count < 0 { text.replace(old, new) } else { text.replacen(old, new, size(count)) };
    Str::new(state, &made)
}

fn is_space(letter: char) -> bool {
    letter.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&letter)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_stripped(state: &mut State, text: Text, letters: Text, how: i64) -> Str {
    let (mut text, letters) = (text.read(), letters.read());
    let leaves = |letter: char| if how >= 4 { is_space(letter) } else { letters.contains(letter) };
    if how & 1 != 0 {
        text = text.trim_start_matches(leaves);
    }
    if how & 2 != 0 {
        text = text.trim_end_matches(leaves);
    }
    Str::new(state, text)
}

fn titled(text: &str) -> String {
    let mut out = String::new();
    let mut inside = false;
    for letter in text.chars() {
        if inside {
            out.extend(letter.to_lowercase());
        } else {
            out.extend(letter.to_uppercase());
        }
        inside = letter.is_alphabetic();
    }
    out
}

fn capitalized(text: &str) -> String {
    let mut letters = text.chars();
    let first = letters.next().map_or(String::new(), |first| first.to_uppercase().collect());
    first + &letters.as_str().to_lowercase()
}

fn swapped(text: &str) -> String {
    let swap = |letter: char| -> String {
        if letter.is_uppercase() { letter.to_lowercase().collect() } else { letter.to_uppercase().collect() }
    };
    text.chars().map(swap).collect()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_cased(state: &mut State, text: Text, how: i64) -> Str {
    let text = text.read();
    let made = match how {
        0 => text.to_uppercase(),
        1 => text.to_lowercase(),
        2 => titled(text),
        3 => capitalized(text),
        _ => swapped(text),
    };
    Str::new(state, &made)
}

fn cased(text: &str, wanted: impl Fn(char) -> bool, other: impl Fn(char) -> bool) -> bool {
    text.chars().any(wanted) && !text.chars().any(other)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_is(_state: &mut State, text: Text, how: i64) -> bool {
    let text = text.read();
    let all = |test: fn(char) -> bool| !text.is_empty() && text.chars().all(test);
    match how {
        0 => all(|c| c.is_ascii_digit() || (!c.is_ascii() && c.is_numeric() && !c.is_alphabetic())),
        1 => all(char::is_alphabetic),
        2 => all(char::is_alphanumeric),
        3 => all(is_space),
        4 => cased(text, char::is_uppercase, char::is_lowercase),
        5 => cased(text, char::is_lowercase, char::is_uppercase),
        6 => text.is_ascii(),
        _ => all(|c| c.is_alphanumeric() || c == '_') && !text.starts_with(char::is_numeric),
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_letter_number(_state: &mut State, text: Text) -> i64 {
    text.read().chars().next().map_or(-1, |letter| i64::from(u32::from(letter)))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_number_letter(state: &mut State, number: i64) -> Str {
    let letter = u32::try_from(number).ok().and_then(char::from_u32);
    Str::new(state, &letter.map_or(String::new(), String::from))
}

fn digits_of(text: &str) -> Option<String> {
    let text = text.trim_matches(is_space);
    let is_fine = !text.starts_with('_') && !text.ends_with('_') && !text.contains("__");
    is_fine.then(|| text.replace('_', ""))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_int_state(_state: &mut State, text: Text, base: i64) -> i64 {
    whole(text.read(), base).err().unwrap_or(0)
}

fn whole(text: &str, base: i64) -> Result<i64, i64> {
    let digits = digits_of(text).ok_or(1)?;
    let base = u32::try_from(base).ok().filter(|base| (2..=36).contains(base)).ok_or(1)?;
    let (sign, rest) = match digits.strip_prefix('-') {
        Some(rest) => ("-", rest),
        None => ("", digits.strip_prefix('+').unwrap_or(&digits)),
    };
    let start = match base {
        16 => "0x",
        8 => "0o",
        2 => "0b",
        _ => "",
    };
    let is_marked = !start.is_empty() && rest.to_ascii_lowercase().starts_with(start);
    let rest = if is_marked { &rest[2..] } else { rest };
    if rest.is_empty() || !rest.chars().all(|digit| digit.is_digit(base)) {
        return Err(1);
    }
    i64::from_str_radix(&format!("{sign}{rest}"), base).map_err(|_| 2)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_int_read(_state: &mut State, text: Text, base: i64) -> i64 {
    whole(text.read(), base).unwrap_or(0)
}

fn real(text: &str) -> Option<f64> {
    let digits = digits_of(text)?;
    let plain = digits.trim_start_matches(['+', '-']).to_ascii_lowercase();
    let is_word = matches!(&*plain, "inf" | "infinity" | "nan");
    let is_number = plain.starts_with(|c: char| c.is_ascii_digit() || c == '.');
    (is_word || is_number).then(|| digits.parse().ok()).flatten()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_is_float(_state: &mut State, text: Text) -> bool {
    real(text.read()).is_some()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_float_read(_state: &mut State, text: Text) -> f64 {
    real(text.read()).unwrap_or(0.0)
}
