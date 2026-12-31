use std::fmt::{Error, Write};

use crate::small::Small;
use crate::specs::{Spec, parsed, problem, simple};
use crate::state::{State, Str, Text};

fn grouped(digits: &str, by: char, every: usize) -> String {
    let mut out = String::new();
    for (at, digit) in digits.chars().enumerate() {
        if at > 0 && (digits.len() - at).is_multiple_of(every) {
            out.push(by);
        }
        out.push(digit);
    }
    out
}

fn padded(spec: &Spec, sign: &str, body: &str, usual: char) -> String {
    let long = sign.chars().count() + body.chars().count();
    let left = spec.width.saturating_sub(long);
    let fill = |count: usize| spec.fill.to_string().repeat(count);
    match spec.align.unwrap_or(usual) {
        '<' => format!("{sign}{body}{}", fill(left)),
        '^' => format!("{}{sign}{body}{}", fill(left / 2), fill(left - left / 2)),
        '=' => format!("{sign}{}{body}", fill(left)),
        _ => format!("{}{sign}{body}", fill(left)),
    }
}

fn zeros(spec: &Spec, sign: &str, whole: &str, rest: &str, every: usize) -> String {
    let Some(by) = spec.group.filter(|_| !whole.is_empty()) else {
        return whole.to_owned();
    };
    let mut digits = whole.to_owned();
    let mut shown = grouped(&digits, by, every);
    while spec.fill == '0' && spec.align == Some('=') && sign.len() + shown.len() + rest.len() < spec.width {
        digits.insert(0, '0');
        shown = grouped(&digits, by, every);
    }
    shown
}

fn sign_of(spec: &Spec, is_negative: bool) -> &'static str {
    match spec.sign {
        _ if is_negative => "-",
        Some('+') => "+",
        Some(' ') => " ",
        _ => "",
    }
}

fn whole_number(value: i64, spec: &Spec) -> String {
    let size = value.unsigned_abs();
    let (digits, start, every) = match spec.how {
        Some('b') => (format!("{size:b}"), "0b", 4),
        Some('o') => (format!("{size:o}"), "0o", 4),
        Some('x') => (format!("{size:x}"), "0x", 4),
        Some('X') => (format!("{size:X}"), "0X", 4),
        Some('c') => {
            let letter = u32::try_from(value).ok().and_then(char::from_u32).unwrap_or('\0');
            return padded(spec, "", &letter.to_string(), '>');
        }
        _ => (size.to_string(), "", 3),
    };
    let sign = format!("{}{}", sign_of(spec, value < 0), if spec.is_alternate { start } else { "" });
    let body = zeros(spec, &sign, &digits, "", every);
    padded(spec, &sign, &body, '>')
}

const EXACT: usize = 1100;

fn fixed(size: f64, digits: usize) -> String {
    format!("{size:.0$}{1}", digits.min(EXACT), "0".repeat(digits.saturating_sub(EXACT)))
}

fn scientific(size: f64, digits: usize) -> String {
    let text = format!("{size:.0$e}", digits.min(EXACT));
    let (mantissa, power) = crate::numbers::halves(&text);
    let mantissa = format!("{mantissa}{}", "0".repeat(digits.saturating_sub(EXACT)));
    crate::numbers::raised(&mantissa, power)
}

fn general(size: f64, digits: usize, is_alternate: bool, shortest: bool) -> String {
    let digits = digits.max(1);
    let text = format!("{size:.0$e}", (digits - 1).min(EXACT));
    let power: i32 = text.split_once('e').and_then(|(_, power)| power.parse().ok()).unwrap_or(0);
    let last = i32::try_from(digits).unwrap_or(i32::MAX) - i32::from(shortest);
    let short = |text: String| {
        if is_alternate || !text.contains('.') {
            return text;
        }
        text.trim_end_matches('0').trim_end_matches('.').to_owned()
    };
    if size != 0.0 && (power < -4 || power >= last) {
        let text = scientific(size, digits - 1);
        let (mantissa, power) = text.split_once('e').unwrap_or((&text, "+00"));
        return format!("{}e{power}", short(mantissa.to_owned()));
    }
    let after = usize::try_from(i64::try_from(digits).unwrap_or(0) - 1 - i64::from(power)).unwrap_or(0);
    let text = short(fixed(size, after));
    if shortest && !text.contains('.') { format!("{text}.0") } else { text }
}

fn digits_of(size: f64, spec: &Spec) -> String {
    let digits = spec.precision.unwrap_or(6);
    match spec.how.unwrap_or(' ') {
        _ if size.is_nan() => "nan".to_owned(),
        _ if size.is_infinite() => "inf".to_owned(),
        'f' | 'F' => fixed(size, digits),
        'e' | 'E' => scientific(size, digits),
        '%' => fixed(size * 100.0, digits),
        'g' | 'G' | 'n' => general(size, digits, spec.is_alternate, false),
        _ if spec.precision.is_some() => general(size, digits, spec.is_alternate, true),
        _ => crate::numbers::shown(size).text().to_owned(),
    }
}

fn quick(
    spec: &Spec,
    is_negative: bool,
    write: impl Fn(&mut Small) -> Result<(), Error>,
    out: &mut Small,
) -> Option<()> {
    if spec.group.is_some() || spec.is_alternate || spec.keeps_zero_plain {
        return None;
    }
    let fill = u8::try_from(spec.fill).ok().filter(u8::is_ascii)?;
    let mut body = Small::new();
    write(&mut body).ok()?;
    let sign = sign_of(spec, is_negative).as_bytes();
    let left = spec.width.saturating_sub(sign.len() + body.bytes().len());
    let (before, inside) = match spec.align.unwrap_or('>') {
        '<' => (0, 0),
        '^' => (left / 2, 0),
        '=' => (0, left),
        _ => (left, 0),
    };
    out.fill(fill, before).ok()?;
    out.add(sign).ok()?;
    out.fill(fill, inside).ok()?;
    out.add(body.bytes()).ok()?;
    out.fill(fill, left - before - inside).ok()
}

fn digits(mut size: u64, out: &mut Small) -> Result<(), Error> {
    let mut made = [0; 20];
    let mut at = made.len();
    loop {
        at -= 1;
        made[at] = b'0' + u8::try_from(size % 10).unwrap_or(0);
        size /= 10;
        if size == 0 {
            return out.add(&made[at..]);
        }
    }
}

fn exact(value: f64, places: usize) -> Option<u64> {
    let bits = value.to_bits();
    let power = (bits >> 52) & 0x7ff;
    let below = u32::try_from(1075_u64.checked_sub(power)?).ok()?;
    if power == 0 || below == 0 || below > 127 {
        return None;
    }
    let size = u128::from((bits & ((1 << 52) - 1)) | (1 << 52)) * 10_u128.pow(u32::try_from(places).ok()?);
    let (whole, rest, half) = (size >> below, size & ((1 << below) - 1), 1 << (below - 1));
    let is_up = rest > half || (rest == half && whole & 1 == 1);
    u64::try_from(whole + u128::from(is_up)).ok()
}

fn quick_fixed(value: f64, places: usize, out: &mut Small) -> Result<(), Error> {
    const MOST: usize = 15;
    let Some(size) = (places <= MOST).then(|| exact(value, places)).flatten() else {
        return write!(out, "{value:.places$}");
    };
    let unit = 10_u64.pow(u32::try_from(places).unwrap_or(0));
    digits(size / unit, out)?;
    if places == 0 {
        return Ok(());
    }
    out.add(b".")?;
    let mut part = Small::new();
    digits(size % unit, &mut part)?;
    out.fill(b'0', places - part.bytes().len())?;
    out.add(part.bytes())
}

fn quick_real(value: f64, spec: &Spec, out: &mut Small) -> Option<()> {
    let places = spec.precision.unwrap_or(6);
    if spec.how != Some('f') || !value.is_finite() || places > 60 {
        return None;
    }
    quick(spec, value.is_sign_negative(), |out| quick_fixed(value.abs(), places, out), out)
}

fn quick_whole(value: i64, spec: &Spec, out: &mut Small) -> Option<()> {
    let size = value.unsigned_abs();
    quick(
        spec,
        value < 0,
        |out| match spec.how {
            None | Some('d') => digits(size, out),
            Some('x') => write!(out, "{size:x}"),
            _ => Err(Error),
        },
        out,
    )
}

fn real(value: f64, spec: &Spec) -> String {
    let how = spec.how.unwrap_or(' ');
    let mut text = digits_of(value.abs(), spec);
    let is_zero = value.is_finite() && !text.contains(|one: char| ('1'..='9').contains(&one));
    let is_negative = value.is_sign_negative() && !value.is_nan() && !(is_zero && spec.keeps_zero_plain);
    let sign = sign_of(spec, is_negative);
    if how.is_ascii_uppercase() {
        text = text.to_uppercase();
    }
    let long = text.bytes().take_while(u8::is_ascii_digit).count();
    if spec.is_alternate && long > 0 && !text.contains('.') {
        text.insert(long, '.');
    }
    let (whole, rest) = text.split_at(long);
    let rest = if how == '%' { format!("{rest}%") } else { rest.to_owned() };
    let whole = zeros(spec, sign, whole, &rest, 3);
    padded(spec, sign, &format!("{whole}{rest}"), '>')
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_format_problem(
    state: &mut State,
    spec: *const u8,
    long: usize,
    of: *const u8,
    wide: usize,
) -> Str {
    let (spec, of) = (Text { start: spec, long }, Text { start: of, long: wide });
    Str::new(state, &problem(spec.read(), of.read()))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_int_formatted(state: &mut State, value: i64, spec: *const u8, long: usize) -> Str {
    let Ok(spec) = parsed(Text { start: spec, long }.read(), "int") else {
        return Str::new(state, "");
    };
    let mut shown = Small::new();
    if quick_whole(value, &spec, &mut shown).is_some() {
        return Str::held(state, shown.bytes());
    }
    let shown = match spec.how {
        Some('e' | 'E' | 'f' | 'F' | 'g' | 'G' | '%') => real(as_real(value), &spec),
        _ => whole_number(value, &spec),
    };
    Str::new(state, &shown)
}

fn as_real(value: i64) -> f64 {
    value.to_string().parse().unwrap_or(0.0)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_float_formatted(state: &mut State, value: f64, spec: *const u8, long: usize) -> Str {
    let Ok(spec) = parsed(Text { start: spec, long }.read(), "float") else {
        return Str::new(state, "");
    };
    let mut shown = Small::new();
    match quick_real(value, &spec, &mut shown) {
        Some(()) => Str::held(state, shown.bytes()),
        None => Str::new(state, &real(value, &spec)),
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_str_formatted(
    state: &mut State,
    value: *const u8,
    long: usize,
    spec: *const u8,
    wide: usize,
) -> Str {
    let value = Text { start: value, long };
    let shown = parsed(Text { start: spec, long: wide }.read(), "str").map_or(String::new(), |spec| {
        let cut: String = value.read().chars().take(spec.precision.unwrap_or(usize::MAX)).collect();
        padded(&spec, "", &cut, '<')
    });
    Str::new(state, &shown)
}

unsafe fn put(into: Text, room: usize, shown: &Small) -> i64 {
    let made = shown.bytes();
    if into.long + made.len() > room {
        return -1;
    }
    let start = into.start.cast_mut().wrapping_add(into.long);
    unsafe { start.copy_from_nonoverlapping(made.as_ptr(), made.len()) };
    i64::try_from(made.len()).unwrap_or(-1)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_put_int(_: &mut State, into: Text, room: usize, value: i64, spec: Text) -> i64 {
    let mut shown = Small::new();
    let spec = simple(spec.bytes()).filter(|spec| spec.precision.is_none());
    match spec.and_then(|spec| quick_whole(value, &spec, &mut shown)) {
        Some(()) => unsafe { put(into, room, &shown) },
        None => -1,
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_put_float(_: &mut State, into: Text, room: usize, value: f64, spec: Text) -> i64 {
    let mut shown = Small::new();
    let done = if spec.long == 0 {
        crate::numbers::put(value, &mut shown).ok()
    } else {
        simple(spec.bytes()).and_then(|spec| quick_real(value, &spec, &mut shown))
    };
    if done.is_none() { -1 } else { unsafe { put(into, room, &shown) } }
}
