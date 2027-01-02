use std::cmp::Ordering;

use crate::state::State;

const DAY: i128 = 86_400_000_000;
const MOST: f64 = 1e23;

fn whole(days: i64, rest: i64) -> i128 {
    i128::from(days) * DAY + i128::from(rest)
}

fn put(into: *mut i64, micros: i128) {
    let days = micros.div_euclid(DAY);
    let end = if days < 0 { i64::MIN } else { i64::MAX };
    unsafe {
        into.write(i64::try_from(days).unwrap_or(end));
        into.add(1).write(i64::try_from(micros.rem_euclid(DAY)).unwrap_or(0));
    }
}

fn is_up(left: u128, half: Ordering) -> bool {
    half == Ordering::Greater || half == Ordering::Equal && left % 2 == 1
}

fn nearest(top: u128, low: u128) -> u128 {
    let (made, rest) = (top / low, top % low);
    made + u128::from(is_up(made, rest.cmp(&(low - rest))))
}

fn signed(made: u128, is_minus: bool) -> i128 {
    let made = i128::try_from(made).unwrap_or(i128::MAX);
    if is_minus { -made } else { made }
}

fn parts(by: f64) -> (u128, i32) {
    let bits = by.abs().to_bits();
    let (power, rest) = (bits >> 52, bits & ((1 << 52) - 1));
    let (made, power) = if power == 0 { (rest, 1) } else { (rest | 1 << 52, power) };
    let zeros = if made == 0 { 0 } else { made.trailing_zeros() };
    let power = i32::try_from(power).unwrap_or(0) + i32::try_from(zeros).unwrap_or(0) - 1075;
    (u128::from(made >> zeros), power)
}

fn multiplied(micros: u128, by: f64) -> u128 {
    let (times, power) = parts(by);
    let (high, low) = ((micros >> 40) * times, (micros & ((1 << 40) - 1)) * times);
    let high = high + (low >> 40);
    let low = low & ((1 << 40) - 1);
    match power.unsigned_abs() {
        up if power >= 0 => ((high << 40) + low) << up.min(127),
        down if down <= 40 => {
            let made = (high << (40 - down)) + (low >> down);
            let rest = low & ((1 << down) - 1);
            let half = if down == 0 { Ordering::Less } else { rest.cmp(&(1 << (down - 1))) };
            made + u128::from(is_up(made, half))
        }
        down if down - 40 > 126 => 0,
        down => {
            let shift = down - 40;
            let (made, rest) = (high >> shift, high & ((1 << shift) - 1));
            let half =
                rest.cmp(&(1 << (shift - 1))).then(if low > 0 { Ordering::Greater } else { Ordering::Equal });
            made + u128::from(is_up(made, half))
        }
    }
}

fn divided(micros: u128, by: f64) -> u128 {
    let (low, power) = parts(by);
    if power > 74 {
        return 0;
    }
    if power >= 0 {
        return nearest(micros, low << power);
    }
    let (mut made, mut rest) = (micros / low, micros % low);
    for _ in 0..-power {
        rest *= 2;
        made = made * 2 + rest / low;
        rest %= low;
    }
    made + u128::from(is_up(made, rest.cmp(&(low - rest))))
}

fn about(of: u128) -> f64 {
    let word = |at: u32| f64::from(u32::try_from((of >> at) & u128::from(u32::MAX)).unwrap_or(0));
    (word(64) * 2f64.powi(32) + word(32)) * 2f64.powi(32) + word(0)
}

fn held(span: *const i64, at: usize) -> i128 {
    unsafe { whole(span.add(at).read(), span.add(at + 1).read()) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_span_scaled(_state: &mut State, span: *mut i64, by: f64, divides: bool) -> bool {
    let micros = held(span, 0);
    let size = micros.unsigned_abs();
    let most = if divides { about(size) / by } else { about(size) * by };
    let made = match size {
        0 => 0,
        _ if most.abs() > MOST => u128::MAX,
        size if divides => divided(size, by),
        size => multiplied(size, by),
    };
    put(span, signed(made, (micros < 0) != by.is_sign_negative()));
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_span_times(_state: &mut State, span: *mut i64, by: i64) -> bool {
    let micros = held(span, 0);
    let end = if (micros < 0) == (by < 0) { i128::MAX } else { i128::MIN };
    put(span, micros.checked_mul(i128::from(by)).unwrap_or(end));
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_span_over(_state: &mut State, span: *mut i64, by: i64, rounds: bool) -> bool {
    let (micros, by) = (held(span, 0), i128::from(by));
    let made = if rounds {
        signed(nearest(micros.unsigned_abs(), by.unsigned_abs()), (micros < 0) != (by < 0))
    } else {
        micros.div_euclid(by) - i128::from(by < 0 && micros.rem_euclid(by) != 0)
    };
    put(span, made);
    false
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_span_count(_state: &mut State, span: *mut i64) -> i64 {
    let (micros, by) = (held(span, 0), held(span, 2));
    let count = micros.div_euclid(by) - i128::from(by < 0 && micros.rem_euclid(by) != 0);
    put(span, micros - count * by);
    let made = i64::try_from(count);
    unsafe { span.add(2).write(i64::from(made.is_err())) };
    made.unwrap_or(0)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_span_ratio(
    _state: &mut State,
    days: i64,
    rest: i64,
    days_by: i64,
    rest_by: i64,
) -> f64 {
    let (top, low) = (whole(days, rest), whole(days_by, rest_by));
    let (size, by) = (top.unsigned_abs(), low.unsigned_abs());
    if size == 0 {
        return if low < 0 { -0.0 } else { 0.0 };
    }
    let bits = |of: u128| i32::try_from(128 - of.leading_zeros()).unwrap_or(0);
    let shift = 55 - bits(size) + bits(by);
    let by = if shift < 0 { by << -shift } else { by };
    let (mut made, mut left) = (size / by, size % by);
    for _ in 0..shift {
        left *= 2;
        made = made * 2 + left / by;
        left %= by;
    }
    made |= u128::from(left != 0);
    let made = about(made) * 2f64.powi(-shift);
    if (top < 0) == (low < 0) { made } else { -made }
}
