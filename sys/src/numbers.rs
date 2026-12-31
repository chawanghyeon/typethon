use std::fmt::{Error, Write};

use crate::small::Small;
use crate::state::State;

const MOST_OF_A_TIE: u32 = 26;

fn may_tie(value: f64) -> bool {
    let bits = value.to_bits();
    let power = (bits >> 52) & 0x7ff;
    let after = 1075_u64.saturating_sub(power.max(1));
    after <= u64::from(MOST_OF_A_TIE + (bits | (1 << 52)).trailing_zeros())
}

fn shortest(value: f64, short: &mut Small) -> Result<(), Error> {
    write!(short, "{value:e}")?;
    if !may_tie(value) {
        return Ok(());
    }
    let mantissa = short.text().split('e').next().unwrap_or("");
    let after = mantissa.split_once('.').map_or(0, |(_, after)| after.len());
    let mut even = Small::new();
    write!(even, "{value:.after$e}")?;
    let is_same = even.text().parse::<f64>().is_ok_and(|again| again.to_bits() == value.to_bits());
    if is_same {
        *short = even;
    }
    Ok(())
}

fn plain(digits: &str, power: i32, out: &mut Small) -> Result<(), Error> {
    let (sign, digits) = digits.strip_prefix('-').map_or(("", digits), |rest| ("-", rest));
    let (first, rest) = digits.split_once('.').unwrap_or((digits, ""));
    out.write_str(sign)?;
    let Ok(after) = usize::try_from(power) else {
        out.write_str("0.")?;
        out.fill(b'0', usize::try_from(-power - 1).unwrap_or(0))?;
        out.write_str(first)?;
        return out.write_str(rest);
    };
    let (whole, part) = rest.split_at(after.min(rest.len()));
    out.write_str(first)?;
    out.write_str(whole)?;
    out.fill(b'0', after - whole.len())?;
    out.write_str(".")?;
    out.write_str(if part.is_empty() { "0" } else { part })
}

pub(crate) fn put(value: f64, out: &mut Small) -> Result<(), Error> {
    if value.is_nan() {
        return out.write_str("nan");
    }
    if value.is_infinite() {
        return out.write_str(if value > 0.0 { "inf" } else { "-inf" });
    }
    let mut short = Small::new();
    shortest(value, &mut short)?;
    let (digits, power) = halves(short.text());
    if (-4..16).contains(&power) {
        return plain(digits, power, out);
    }
    out.write_str(&raised(digits, power))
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
