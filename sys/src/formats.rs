use crate::state::{State, Str, Text};

struct Spec {
    fill: char,
    align: Option<char>,
    sign: char,
    is_alternate: bool,
    width: usize,
    group: Option<char>,
    precision: Option<usize>,
    how: Option<char>,
}

fn number(rest: &mut &str) -> Option<usize> {
    let long = rest.bytes().take_while(u8::is_ascii_digit).count();
    let (digits, after) = rest.split_at(long);
    *rest = after;
    digits.parse().ok()
}

fn taken(rest: &mut &str, wanted: &str) -> Option<char> {
    let first = rest.chars().next().filter(|letter| wanted.contains(*letter))?;
    *rest = &rest[first.len_utf8()..];
    Some(first)
}

fn parsed(text: &str) -> Option<Spec> {
    let mut rest = text;
    let mut spec = Spec {
        fill: ' ',
        align: None,
        sign: '-',
        is_alternate: false,
        width: 0,
        group: None,
        precision: None,
        how: None,
    };
    let mut letters = text.chars();
    if let (Some(fill), Some(align @ ('<' | '>' | '=' | '^'))) = (letters.next(), letters.next()) {
        (spec.fill, spec.align) = (fill, Some(align));
        rest = letters.as_str();
    } else {
        spec.align = taken(&mut rest, "<>=^");
    }
    spec.sign = taken(&mut rest, "+- ").unwrap_or('-');
    spec.is_alternate = taken(&mut rest, "#").is_some();
    if taken(&mut rest, "0").is_some() && spec.align.is_none() {
        (spec.fill, spec.align) = ('0', Some('='));
    }
    spec.width = number(&mut rest).unwrap_or(0);
    spec.group = taken(&mut rest, ",_");
    if taken(&mut rest, ".").is_some() {
        spec.precision = Some(number(&mut rest)?);
    }
    spec.how = rest.chars().next();
    rest = spec.how.map_or(rest, |how| &rest[how.len_utf8()..]);
    rest.is_empty().then_some(spec)
}

fn problem(text: &str, of: &str) -> String {
    let Some(spec) = parsed(text) else {
        return format!("Invalid format specifier '{text}' for object of type '{of}'");
    };
    if of == "str" { text_problem(&spec) } else { number_problem(&spec, of) }
}

fn unknown(how: char, of: &str) -> String {
    format!("Unknown format code '{how}' for object of type '{of}'")
}

fn text_problem(spec: &Spec) -> String {
    match spec.how {
        Some(how) if how != 's' => unknown(how, "str"),
        _ if spec.align == Some('=') => "'=' alignment not allowed in string format specifier".to_owned(),
        _ if spec.sign != '-' => "Sign not allowed in string format specifier".to_owned(),
        _ => String::new(),
    }
}

fn number_problem(spec: &Spec, of: &str) -> String {
    let known = if of == "float" { "eEfFgGn%" } else { "bcdoxXneEfFgG%" };
    let is_whole = of != "float" && spec.how.is_none_or(|how| "bcdoxXn".contains(how));
    match spec.how {
        Some(how) if !known.contains(how) => unknown(how, of),
        _ if is_whole && spec.precision.is_some() => {
            "Precision not allowed in integer format specifier".to_owned()
        }
        _ => String::new(),
    }
}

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
    let Some(by) = spec.group else {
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
        '+' => "+",
        ' ' => " ",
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
            return padded(spec, "", &letter.to_string(), '<');
        }
        _ => (size.to_string(), "", 3),
    };
    let sign = format!("{}{}", sign_of(spec, value < 0), if spec.is_alternate { start } else { "" });
    let body = zeros(spec, &sign, &digits, "", every);
    padded(spec, &sign, &body, '>')
}

fn scientific(size: f64, digits: usize) -> String {
    let text = format!("{size:.digits$e}");
    let (mantissa, power) = crate::numbers::halves(&text);
    crate::numbers::raised(mantissa, power)
}

fn general(size: f64, digits: usize, is_alternate: bool, shortest: bool) -> String {
    let digits = digits.max(1);
    let text = format!("{size:.0$e}", digits - 1);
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
    let text = short(format!("{size:.after$}"));
    if shortest && !text.contains('.') { format!("{text}.0") } else { text }
}

fn digits_of(size: f64, spec: &Spec) -> String {
    let digits = spec.precision.unwrap_or(6);
    match spec.how.unwrap_or(' ') {
        _ if size.is_nan() => "nan".to_owned(),
        _ if size.is_infinite() => "inf".to_owned(),
        'f' | 'F' => format!("{size:.digits$}"),
        'e' | 'E' => scientific(size, digits),
        '%' => format!("{:.digits$}", size * 100.0),
        'g' | 'G' | 'n' => general(size, digits, spec.is_alternate, false),
        _ if spec.precision.is_some() => general(size, digits, spec.is_alternate, true),
        _ => crate::numbers::shown(size),
    }
}

fn real(value: f64, spec: &Spec) -> String {
    let sign = sign_of(spec, value.is_sign_negative() && !value.is_nan());
    let how = spec.how.unwrap_or(' ');
    let mut text = digits_of(value.abs(), spec);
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
    let shown = parsed(Text { start: spec, long }.read()).map_or(String::new(), |spec| match spec.how {
        Some('e' | 'E' | 'f' | 'F' | 'g' | 'G' | '%') => real(as_real(value), &spec),
        _ => whole_number(value, &spec),
    });
    Str::new(state, &shown)
}

fn as_real(value: i64) -> f64 {
    value.to_string().parse().unwrap_or(0.0)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_float_formatted(state: &mut State, value: f64, spec: *const u8, long: usize) -> Str {
    let shown = parsed(Text { start: spec, long }.read()).map_or(String::new(), |spec| real(value, &spec));
    Str::new(state, &shown)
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
    let shown = parsed(Text { start: spec, long: wide }.read()).map_or(String::new(), |spec| {
        let cut: String = value.read().chars().take(spec.precision.unwrap_or(usize::MAX)).collect();
        padded(&spec, "", &cut, '<')
    });
    Str::new(state, &shown)
}
