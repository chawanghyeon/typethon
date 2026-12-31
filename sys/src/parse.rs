use crate::letters::decimal;
use crate::state::{State, Text};
use crate::strings::is_space;

const LONGEST: usize = 4300;
const TOO_LONG: i64 = 10;

enum Bad {
    Form,
    Size,
    Base,
    Long(usize),
}

fn plain(text: &str) -> String {
    let digit = |letter: char| match decimal(letter) {
        Some(value) if !letter.is_ascii() => char::from_digit(value, 10).unwrap_or(letter),
        _ => letter,
    };
    text.trim_matches(is_space).chars().map(digit).collect()
}

fn signed(text: &str) -> (bool, &str) {
    match text.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, text.strip_prefix('+').unwrap_or(text)),
    }
}

fn marked(text: &str, base: u32) -> (u32, &str) {
    let of = match text.as_bytes() {
        [b'0', b'x' | b'X', ..] => 16,
        [b'0', b'o' | b'O', ..] => 8,
        [b'0', b'b' | b'B', ..] => 2,
        _ => return (if base == 0 { 10 } else { base }, text),
    };
    if base != of && base != 0 {
        return (base, text);
    }
    let rest = &text[2..];
    (of, rest.strip_prefix('_').unwrap_or(rest))
}

fn is_split_well(run: &str) -> bool {
    !run.is_empty() && !run.starts_with('_') && !run.ends_with('_') && !run.contains("__")
}

fn digits_of(rest: &str, of: u32) -> Result<String, Bad> {
    let end = rest.find(|c: char| !c.is_digit(of) && c != '_').unwrap_or(rest.len());
    let (run, more) = rest.split_at(end);
    if !is_split_well(run) {
        return Err(Bad::Form);
    }
    let digits = run.replace('_', "");
    if digits.len() > LONGEST && !of.is_power_of_two() {
        return Err(Bad::Long(digits.len()));
    }
    if more.is_empty() { Ok(digits) } else { Err(Bad::Form) }
}

fn quick(text: &str) -> Option<i64> {
    let (is_below, digits) = signed(text);
    if digits.is_empty() || digits.len() > 18 {
        return None;
    }
    let mut made = 0;
    for byte in digits.bytes() {
        let digit = byte.wrapping_sub(b'0');
        if digit > 9 {
            return None;
        }
        made = made * 10 + i64::from(digit);
    }
    Some(if is_below { -made } else { made })
}

fn whole(text: &str, base: i64) -> Result<i64, Bad> {
    if let Some(made) = (base == 10).then(|| quick(text.trim_ascii())).flatten() {
        return Ok(made);
    }
    let base = u32::try_from(base).ok().filter(|base| *base == 0 || (2..=36).contains(base));
    let base = base.ok_or(Bad::Base)?;
    let text = plain(text);
    let (is_below, rest) = signed(&text);
    let (of, rest) = marked(rest, base);
    let digits = digits_of(rest, of)?;
    if base == 0 && of == 10 && digits.starts_with('0') && digits.contains(|c| c != '0') {
        return Err(Bad::Form);
    }
    let sign = if is_below { "-" } else { "" };
    i64::from_str_radix(&format!("{sign}{digits}"), of).map_err(|_| Bad::Size)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_int_state(_state: &mut State, text: Text, base: i64) -> i64 {
    match whole(text.read(), base) {
        Ok(_) => 0,
        Err(Bad::Form) => 1,
        Err(Bad::Size) => 2,
        Err(Bad::Base) => 3,
        Err(Bad::Long(count)) => i64::try_from(count).unwrap_or(i64::MAX).max(TOO_LONG),
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_int_read(_state: &mut State, text: Text, base: i64) -> i64 {
    whole(text.read(), base).unwrap_or(0)
}

fn real(text: &str) -> Option<f64> {
    if signed(text).1.starts_with(|one: char| one.is_ascii_digit())
        && let Ok(made) = text.parse()
    {
        return Some(made);
    }
    let text = plain(text);
    let inside = |at: usize| {
        let is_digit =
            |at: Option<usize>| at.and_then(|at| text.as_bytes().get(at)).is_some_and(u8::is_ascii_digit);
        is_digit(at.checked_sub(1)) && is_digit(Some(at + 1))
    };
    if !text.match_indices('_').all(|(at, _)| inside(at)) {
        return None;
    }
    let digits = text.replace('_', "");
    let rest = signed(&digits).1.to_ascii_lowercase();
    let is_word = matches!(&*rest, "inf" | "infinity" | "nan");
    let is_number = rest.starts_with(|c: char| c.is_ascii_digit() || c == '.');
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
