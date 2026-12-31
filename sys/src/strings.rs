use crate::letters::{decimal, is_digit, is_letter, is_numeric, is_word};
use crate::seek;
use crate::state::{HEADER, State, Str, Text, out_of_memory, tt_alloc};

pub(crate) fn size(n: i64) -> usize {
    usize::try_from(n).unwrap_or(0)
}

pub(crate) fn signed(n: usize) -> i64 {
    i64::try_from(n).unwrap_or(i64::MAX)
}

fn byte_of(whole: Text, letter: usize) -> usize {
    if whole.is_ascii() {
        return letter.min(whole.long);
    }
    let text = whole.read();
    text.char_indices().nth(letter).map_or(text.len(), |(at, _)| at)
}

fn letters_before(text: Text, byte: usize) -> i64 {
    signed(if text.is_ascii() { byte } else { text.read()[..byte].chars().count() })
}

fn cut(state: &mut State, whole: Text, part: &str) -> Str {
    let letters = if whole.is_ascii() { part.len() } else { part.chars().count() };
    Str::made(state, part.as_bytes(), letters)
}

fn part<'t>(text: Text, start: i64, stop: i64) -> Option<(usize, &'t str)> {
    let long = signed(text.letters());
    let placed = |at: i64| if at < 0 { (at + long).max(0) } else { at };
    let (start, stop) = (placed(start), placed(stop).min(long));
    if start > stop {
        return None;
    }
    let (start, stop) = (byte_of(text, size(start)), byte_of(text, size(stop)));
    Some((start, &text.read()[start..stop]))
}

fn sought(text: Text, (start, stop): (i64, i64), found: impl Fn(&str) -> Option<usize>) -> i64 {
    let at = part(text, start, stop).and_then(|(first, inside)| found(inside).map(|at| first + at));
    at.map_or(-1, |at| letters_before(text, at))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_text_hash(_state: &mut State, text: Text) -> i64 {
    let mut hash = 0x51_7c_c1_b7_27_22_0a_95_u64 ^ u64::try_from(text.long).unwrap_or(0);
    for part in text.bytes().chunks(8) {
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
    if step == 1 {
        let first = byte_of(text, size(start));
        let last = byte_of(text, size(start).saturating_add(size(count)));
        return cut(state, text, &text.read()[first..last]);
    }
    let text = text.read();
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
    sought(text, (start, stop), |inside| seek::sought(inside.as_bytes(), wanted.bytes()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_last(_state: &mut State, text: Text, wanted: Text, start: i64, stop: i64) -> i64 {
    sought(text, (start, stop), |inside| inside.rfind(wanted.read()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_count(_state: &mut State, text: Text, wanted: Text) -> i64 {
    if wanted.long == 0 {
        return signed(text.letters() + 1);
    }
    signed(seek::all(text.read(), wanted.read()).count())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_byte_seek(_state: &mut State, text: Text, wanted: Text, start: i64) -> i64 {
    let found = seek::sought(&text.bytes()[size(start)..], wanted.bytes());
    found.map_or(-1, |at| signed(at) + start)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_byte_cut(state: &mut State, text: Text, start: i64, stop: i64) -> Str {
    if text.is_ascii() {
        return Str::held(state, &text.bytes()[size(start)..size(stop)]);
    }
    cut(state, text, &text.read()[size(start)..size(stop)])
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_stands(_state: &mut State, text: Text, wanted: Text, last: bool) -> bool {
    let (text, wanted) = (text.read(), wanted.read());
    if last { text.ends_with(wanted) } else { text.starts_with(wanted) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_replaced(state: &mut State, text: Text, old: Text, count: i64, new: Text) -> Str {
    let letters = text.letters();
    let (text, old, new) = (text.read(), old.read(), new.read());
    if !old.is_empty() {
        let most = if count < 0 { usize::MAX } else { size(count) };
        let changed = seek::all(text, old).take(most).count();
        if changed == 0 {
            return Str::made(state, text.as_bytes(), letters);
        }
        let long = text.len() - changed * old.len() + changed * new.len();
        let letters = letters + changed * new.chars().count() - changed * old.chars().count();
        return Str::filled(state, long, letters, |out| {
            let (mut from, mut to) = (0, 0);
            let mut put = |piece: &str| {
                out[to..to + piece.len()].copy_from_slice(piece.as_bytes());
                to += piece.len();
            };
            for at in seek::all(text, old).take(most) {
                put(&text[from..at]);
                put(new);
                from = at + old.len();
            }
            put(&text[from..]);
        });
    }
    let made = if count < 0 { text.replace(old, new) } else { text.replacen(old, new, size(count)) };
    Str::new(state, &made)
}

pub(crate) fn is_space(letter: char) -> bool {
    letter.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&letter)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_stripped(state: &mut State, text: Text, letters: Text, how: i64) -> Str {
    if text.is_ascii() && how >= 4 {
        let is_white = |byte: &u8| matches!(byte, 9..=13 | 28..=32);
        let bytes = text.bytes();
        let start = if how & 1 == 0 { Some(0) } else { bytes.iter().position(|byte| !is_white(byte)) };
        let end = if how & 2 == 0 {
            Some(text.long)
        } else {
            bytes.iter().rposition(|byte| !is_white(byte)).map(|at| at + 1)
        };
        let start = start.unwrap_or(text.long);
        let end = end.unwrap_or(0).max(start);
        return Str::held(state, &bytes[start..end]);
    }
    let (whole, letters) = (text, letters.read());
    let mut text = whole.read();
    let leaves = |letter: char| if how >= 4 { is_space(letter) } else { letters.contains(letter) };
    if how & 1 != 0 {
        text = text.trim_start_matches(leaves);
    }
    if how & 2 != 0 {
        text = text.trim_end_matches(leaves);
    }
    cut(state, whole, text)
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
    if how < 2 && text.is_ascii() && text.long > 1 {
        let (first, last) = if how == 0 { (b'a', b'z') } else { (b'A', b'Z') };
        return Str::filled(state, text.long, text.long, |out| {
            for (into, byte) in out.iter_mut().zip(text.bytes()) {
                *into = byte ^ (u8::from((first..=last).contains(byte)) << 5);
            }
        });
    }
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
    if text.is_ascii() && how < 4 {
        let test = match how {
            0 => u8::is_ascii_digit,
            1 => u8::is_ascii_alphabetic,
            2 => u8::is_ascii_alphanumeric,
            _ => |byte: &u8| matches!(byte, 9..=13 | 28..=32),
        };
        return text.long > 0 && text.bytes().iter().all(test);
    }
    let text = text.read();
    let all = |test: &dyn Fn(char) -> bool| !text.is_empty() && text.chars().all(test);
    match how {
        0 => all(&is_digit),
        1 => all(&is_letter),
        2 => all(&is_word),
        3 => all(&is_space),
        4 => cased(text, char::is_uppercase, char::is_lowercase),
        5 => cased(text, char::is_lowercase, char::is_uppercase),
        6 => text.is_ascii(),
        7 => all(&|c| is_word(c) || c == '_') && !text.starts_with(is_numeric),
        8 => all(&|c| decimal(c).is_some()),
        _ => all(&is_numeric),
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

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_space_from(_state: &mut State, text: Text, start: i64, wanted: bool) -> i64 {
    let inside = &text.read()[size(start)..];
    let found = inside.char_indices().find(|(_, letter)| is_space(*letter) == wanted);
    found.map_or(signed(text.long), |(at, _)| signed(at) + start)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_extend(state: &mut State, place: &mut Str, more: Text) -> bool {
    let long = place.long + more.long;
    if more.long == 0 {
        return false;
    }
    unsafe {
        if *place.block != 1 {
            let old = *place;
            let block = tt_alloc(state, HEADER + long + long / 2).cast::<i64>();
            block.copy_from_nonoverlapping(old.block, HEADER / 8);
            *block = 1;
            let bytes = old.text().bytes();
            block.byte_add(HEADER).cast::<u8>().copy_from_nonoverlapping(bytes.as_ptr(), bytes.len());
            place.block = block;
            old.drop(state);
        } else if state.heap.room(place.block.cast()) < HEADER + long {
            let grown = state.heap.grown(place.block.cast(), HEADER + long + long / 2);
            if grown.is_null() {
                out_of_memory();
            }
            place.block = grown.cast();
        }
        let end = place.block.byte_add(HEADER + place.long).cast::<u8>();
        end.copy_from_nonoverlapping(more.start, more.long);
        *place.block.add(1) += signed(more.letters());
    }
    place.long = long;
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_put_digits(_state: &mut State, into: Text, at: i64, value: i64) -> i64 {
    const PAIRS: &[u8; 200] = b"0001020304050607080910111213141516171819\
2021222324252627282930313233343536373839404142434445464748495051525354555657585960616263646566676869\
707172737475767778798081828384858687888990919293949596979899";
    let mut left = value.unsigned_abs();
    let mut made = [0_u8; 20];
    let mut first = made.len();
    loop {
        first -= 1;
        let pair = usize::try_from(left % 100).unwrap_or(0) * 2;
        made[first] = PAIRS[pair + 1];
        left /= 100;
        if left > 0 || pair >= 20 {
            first -= 1;
            made[first] = PAIRS[pair];
        }
        if left == 0 {
            break;
        }
    }
    if value < 0 {
        first -= 1;
        made[first] = b'-';
    }
    let made = &made[first..];
    unsafe { into.start.add(size(at)).cast_mut().copy_from_nonoverlapping(made.as_ptr(), made.len()) };
    signed(made.len())
}
