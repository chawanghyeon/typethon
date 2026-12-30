use crate::state::State;

fn shortest(value: f64) -> String {
    let short = format!("{value:e}");
    let mantissa = short.split('e').next().unwrap_or("");
    let after = mantissa.split_once('.').map_or(0, |(_, after)| after.len());
    let even = format!("{value:.after$e}");
    if even.parse::<f64>().is_ok_and(|again| again.to_bits() == value.to_bits()) { even } else { short }
}

fn plain(digits: &str, power: i32) -> String {
    let (sign, digits) = digits.strip_prefix('-').map_or(("", digits), |rest| ("-", rest));
    let all: String = digits.chars().filter(|c| *c != '.').collect();
    let before = usize::try_from(power + 1).unwrap_or(0);
    if before == 0 {
        let zeros = "0".repeat(usize::try_from(-power - 1).unwrap_or(0));
        return format!("{sign}0.{zeros}{all}");
    }
    let padded = format!("{all:0<before$}");
    let (whole, rest) = padded.split_at(before);
    format!("{sign}{whole}.{}", if rest.is_empty() { "0" } else { rest })
}

pub(crate) fn shown(value: f64) -> String {
    if value.is_nan() {
        return "nan".to_owned();
    }
    if value.is_infinite() {
        return if value > 0.0 { "inf" } else { "-inf" }.to_owned();
    }
    let short = shortest(value);
    let (digits, power) = halves(&short);
    if (-4..16).contains(&power) {
        return plain(digits, power);
    }
    raised(digits, power)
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
