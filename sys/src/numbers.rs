use std::fmt::{Error, Write};

use crate::shortest::shortest;
use crate::small::Small;
use crate::state::State;

pub(crate) struct Digits {
    made: [u8; 20],
    first: usize,
}

impl Digits {
    #[inline]
    pub(crate) fn of(left: u64) -> Self {
        Self::at_least(left, 1)
    }

    #[inline]
    pub(crate) fn at_least(mut left: u64, count: usize) -> Self {
        const PAIRS: &[u8; 200] = b"0001020304050607080910111213141516171819\
2021222324252627282930313233343536373839404142434445464748495051525354555657585960616263646566676869\
707172737475767778798081828384858687888990919293949596979899";
        let mut made = [b'0'; 20];
        let mut first = made.len();
        while left >= 10 {
            let pair = usize::try_from(left % 100).unwrap_or(0) * 2;
            left /= 100;
            first -= 2;
            made[first] = PAIRS[pair];
            made[first + 1] = PAIRS[pair + 1];
        }
        if left > 0 {
            first -= 1;
            made[first] = b'0' + u8::try_from(left).unwrap_or(0);
        }
        Self { made, first: first.min(made.len().saturating_sub(count)) }
    }

    pub(crate) fn bytes(&self) -> &[u8] {
        &self.made[self.first..]
    }
}

fn smallest(value: f64, digits: &mut Small) -> Result<i64, Error> {
    let mut short = Small::new();
    write!(short, "{value:e}")?;
    let mantissa = short.text().split('e').next().unwrap_or("");
    let after = mantissa.split_once('.').map_or(0, |(_, after)| after.len());
    let mut even = Small::new();
    write!(even, "{value:.after$e}")?;
    let is_same = even.text().parse::<f64>().is_ok_and(|again| again.to_bits() == value.to_bits());
    let (mantissa, power) = halves(if is_same { even.text() } else { short.text() });
    mantissa.split('.').try_for_each(|part| digits.write_str(part))?;
    Ok(i64::from(power))
}

fn plain(digits: &[u8], power: i64, out: &mut Small) -> Result<(), Error> {
    let Ok(after) = usize::try_from(power) else {
        out.add(b"0.")?;
        out.fill(b'0', usize::try_from(-power - 1).unwrap_or(0))?;
        return out.add(digits);
    };
    let (whole, part) = digits.split_at(digits.len().min(after + 1));
    out.add(whole)?;
    out.fill(b'0', after + 1 - whole.len())?;
    out.add(b".")?;
    out.add(if part.is_empty() { b"0" } else { part })
}

pub(crate) fn put(value: f64, out: &mut Small) -> Result<(), Error> {
    if value.is_nan() {
        return out.write_str("nan");
    }
    if value.is_sign_negative() {
        out.add(b"-")?;
    }
    if value.is_infinite() {
        return out.write_str("inf");
    }
    if value == 0.0 {
        return out.add(b"0.0");
    }
    if let Some((made, tens)) = shortest(value) {
        let digits = Digits::of(made);
        let power = tens + i64::try_from(digits.bytes().len()).unwrap_or(0) - 1;
        return placed(digits.bytes(), power, out);
    }
    let mut digits = Small::new();
    let power = smallest(value.abs(), &mut digits)?;
    placed(digits.bytes(), power, out)
}

fn placed(digits: &[u8], power: i64, out: &mut Small) -> Result<(), Error> {
    if (-4..16).contains(&power) {
        return plain(digits, power, out);
    }
    let (first, rest) = digits.split_at(1);
    out.add(first)?;
    if !rest.is_empty() {
        out.add(b".")?;
        out.add(rest)?;
    }
    let sign = if power < 0 { '-' } else { '+' };
    write!(out, "e{sign}{:02}", power.unsigned_abs())
}

pub(crate) fn shown(value: f64) -> Small {
    let mut out = Small::new();
    let done = put(value, &mut out);
    debug_assert!(done.is_ok());
    out
}

pub(crate) fn halves(text: &str) -> (&str, i32) {
    let (digits, power) = text.split_once('e').unwrap_or((text, "0"));
    (digits, power.parse().unwrap_or(0))
}

pub(crate) fn raised(digits: &str, power: i32) -> String {
    let sign = if power < 0 { '-' } else { '+' };
    format!("{digits}e{sign}{:02}", power.unsigned_abs())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_round_digits(_state: &mut State, value: f64, digits: i64) -> f64 {
    let exact = format!("{value:.17e}");
    let power: i64 = exact.split_once('e').and_then(|(_, p)| p.parse().ok()).unwrap_or(0);
    let kept = power.saturating_add(digits);
    if kept >= 17 {
        return value;
    }
    if digits >= 0 {
        let digits = usize::try_from(digits).unwrap_or(0);
        return format!("{value:.digits$}").parse().unwrap_or(value);
    }
    let zero = 0.0_f64.copysign(value);
    if kept < -1 {
        return zero;
    }
    if kept == -1 {
        let half = format!("5e{power}").parse().unwrap_or(f64::MAX);
        let up = format!("1e{}", power + 1).parse::<f64>().unwrap_or(f64::MAX);
        return if value.abs() > half { up.copysign(value) } else { zero };
    }
    let kept = usize::try_from(kept).unwrap_or(0);
    format!("{value:.kept$e}").parse().unwrap_or(value)
}
