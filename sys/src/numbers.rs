use crate::state::State;

pub(crate) fn shown(value: f64) -> String {
    if value.is_nan() {
        return "nan".to_owned();
    }
    if value.is_infinite() {
        return if value > 0.0 { "inf" } else { "-inf" }.to_owned();
    }
    let short = format!("{value:e}");
    let (digits, power) = short.split_once('e').unwrap_or((&short, "0"));
    let power: i32 = power.parse().unwrap_or(0);
    if (-4..16).contains(&power) {
        let plain = value.to_string();
        return if plain.contains('.') { plain } else { plain + ".0" };
    }
    let sign = if power < 0 { '-' } else { '+' };
    format!("{digits}e{sign}{:02}", power.unsigned_abs())
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_raw_round_digits(_state: &mut State, value: f64, digits: i64) -> f64 {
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
