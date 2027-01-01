const TOO_LONG: &str = "Too many decimal digits in format string";

pub(crate) struct Spec {
    pub(crate) fill: char,
    pub(crate) align: Option<char>,
    pub(crate) sign: Option<char>,
    pub(crate) is_alternate: bool,
    pub(crate) keeps_zero_plain: bool,
    pub(crate) width: usize,
    pub(crate) group: Option<char>,
    pub(crate) precision: Option<usize>,
    pub(crate) how: Option<char>,
}

impl Spec {
    #[inline]
    pub(crate) fn is_plain(&self) -> bool {
        self.group.is_none() && !self.is_alternate && !self.keeps_zero_plain
    }
}

fn number(rest: &mut &str) -> Result<Option<usize>, String> {
    let mut found: Option<i64> = None;
    while let Some(digit) = rest.chars().next().and_then(crate::letters::decimal) {
        let known = found.unwrap_or(0).checked_mul(10).and_then(|n| n.checked_add(i64::from(digit)));
        found = Some(known.ok_or(TOO_LONG)?);
        *rest = &rest[rest.chars().next().map_or(0, char::len_utf8)..];
    }
    Ok(found.and_then(|n| usize::try_from(n).ok()))
}

fn taken(rest: &mut &str, wanted: &str) -> Option<char> {
    let first = *rest.as_bytes().first()?;
    if !wanted.as_bytes().contains(&first) {
        return None;
    }
    *rest = &rest[1..];
    Some(char::from(first))
}

fn grouping(rest: &mut &str) -> Result<Option<char>, String> {
    let comma = taken(rest, ",");
    let line = taken(rest, "_");
    if line.is_some() && (comma.is_some() || rest.starts_with(',')) {
        return Err("Cannot specify both ',' and '_'.".to_owned());
    }
    Ok(comma.or(line))
}

fn sized(spec: &mut Spec, rest: &mut &str, has_fill: bool, of: &str) -> Result<(), String> {
    if !has_fill && taken(rest, "0").is_some() {
        spec.fill = '0';
        if of != "str" {
            spec.align = spec.align.or(Some('='));
        }
    }
    spec.width = number(rest)?.unwrap_or(0);
    spec.group = grouping(rest)?;
    if taken(rest, ".").is_some() {
        spec.precision = Some(number(rest)?.ok_or("Format specifier missing precision")?);
    }
    Ok(())
}

const PLAIN: Spec = Spec {
    fill: ' ',
    align: None,
    sign: None,
    is_alternate: false,
    keeps_zero_plain: false,
    width: 0,
    group: None,
    precision: None,
    how: None,
};

fn count(bytes: &mut &[u8]) -> Option<usize> {
    let mut found = None;
    while let [digit @ b'0'..=b'9', rest @ ..] = bytes {
        found = Some(found.unwrap_or(0) * 10 + usize::from(digit - b'0'));
        *bytes = rest;
    }
    found
}

pub(crate) fn simple(mut text: &[u8]) -> Option<Spec> {
    if text.len() > 8 {
        return None;
    }
    let is_filled = text.first() == Some(&b'0');
    let width = count(&mut text).unwrap_or(0);
    let mut precision = None;
    if let [b'.', rest @ ..] = text {
        text = rest;
        precision = Some(count(&mut text)?);
    }
    let how = match text {
        [] => None,
        [how @ (b'd' | b'f' | b'x')] => Some(char::from(*how)),
        _ => return None,
    };
    let (fill, align) = if is_filled { ('0', Some('=')) } else { (' ', None) };
    Some(Spec { fill, align, width, precision, how, ..PLAIN })
}

pub(crate) fn parsed(text: &str, of: &str) -> Result<Spec, String> {
    let mut rest = text;
    let mut spec = PLAIN;
    let mut letters = text.chars();
    let mut has_fill = false;
    if let (Some(fill), Some(align @ ('<' | '>' | '=' | '^'))) = (letters.next(), letters.next()) {
        (spec.fill, spec.align, has_fill) = (fill, Some(align), true);
        rest = letters.as_str();
    } else {
        spec.align = taken(&mut rest, "<>=^");
    }
    spec.sign = taken(&mut rest, "+- ");
    spec.keeps_zero_plain = taken(&mut rest, "z").is_some();
    spec.is_alternate = taken(&mut rest, "#").is_some();
    sized(&mut spec, &mut rest, has_fill, of)?;
    let mut letters = rest.chars();
    spec.how = letters.next();
    if !letters.as_str().is_empty() {
        return Err(format!("Invalid format specifier '{text}' for object of type '{of}'"));
    }
    let how = if of == "str" { spec.how.or(Some('s')) } else { spec.how };
    match (spec.group, how) {
        (Some(by), Some(how)) if !"defgEFG%".contains(how) && (by == ',' || !"boxX".contains(how)) => {
            Err(format!("Cannot specify '{by}' with '{}'.", told(how)))
        }
        _ => Ok(spec),
    }
}

fn told(how: char) -> String {
    if ('!'..='\x7f').contains(&how) { how.to_string() } else { format!("\\x{:x}", u32::from(how)) }
}

pub(crate) fn problem(text: &str, of: &str) -> String {
    let spec = match parsed(text, of) {
        Ok(spec) => spec,
        Err(problem) => return problem,
    };
    let known = match of {
        "str" => "s",
        "float" => "eEfFgGn%",
        _ => "bcdoxXneEfFgG%",
    };
    let found = match spec.how {
        Some(how) if !known.contains(how) => {
            return format!("Unknown format code '{}' for object of type '{of}'", told(how));
        }
        _ if of == "str" => text_problem(&spec),
        Some('e' | 'E' | 'f' | 'F' | 'g' | 'G' | '%') => real_problem(&spec),
        _ if of == "float" => real_problem(&spec),
        _ => whole_problem(&spec),
    };
    found.unwrap_or_default().to_owned()
}

fn text_problem(spec: &Spec) -> Option<&'static str> {
    match spec.sign {
        Some(' ') => return Some("Space not allowed in string format specifier"),
        Some(_) => return Some("Sign not allowed in string format specifier"),
        None => {}
    }
    if spec.keeps_zero_plain {
        return Some("Negative zero coercion (z) not allowed in string format specifier");
    }
    if spec.is_alternate {
        return Some("Alternate form (#) not allowed in string format specifier");
    }
    (spec.align == Some('=')).then_some("'=' alignment not allowed in string format specifier")
}

fn real_problem(spec: &Spec) -> Option<&'static str> {
    spec.precision.filter(|digits| *digits > 2_147_482_623).map(|_| "precision too big")
}

fn whole_problem(spec: &Spec) -> Option<&'static str> {
    if spec.precision.is_some() {
        return Some("Precision not allowed in integer format specifier");
    }
    if spec.keeps_zero_plain {
        return Some("Negative zero coercion (z) not allowed in integer format specifier");
    }
    if spec.how != Some('c') {
        return None;
    }
    if spec.sign.is_some() {
        return Some("Sign not allowed with integer format specifier 'c'");
    }
    spec.is_alternate.then_some("Alternate form (#) not allowed with integer format specifier 'c'")
}
