use crate::state::State;

unsafe extern "C" {
    safe fn acosh(x: f64) -> f64;
    safe fn asinh(x: f64) -> f64;
    safe fn atanh(x: f64) -> f64;
    safe fn erf(x: f64) -> f64;
    safe fn erfc(x: f64) -> f64;
    safe fn ldexp(x: f64, power: i32) -> f64;
    safe fn nextafter(x: f64, y: f64) -> f64;
    safe fn remainder(x: f64, y: f64) -> f64;
}

macro_rules! of_one {
    ($($name:ident = $how:expr;)*) => {
        $(#[unsafe(no_mangle)]
        extern "C" fn $name(_state: &mut State, x: f64) -> f64 {
            $how(x)
        })*
    };
}

macro_rules! of_two {
    ($($name:ident = $how:expr;)*) => {
        $(#[unsafe(no_mangle)]
        extern "C" fn $name(_state: &mut State, x: f64, y: f64) -> f64 {
            $how(x, y)
        })*
    };
}

of_one! {
    tt_math_acos = f64::acos;
    tt_math_acosh = acosh;
    tt_math_asin = f64::asin;
    tt_math_asinh = asinh;
    tt_math_atan = f64::atan;
    tt_math_atanh = atanh;
    tt_math_cbrt = f64::cbrt;
    tt_math_cos = f64::cos;
    tt_math_cosh = f64::cosh;
    tt_math_erf = erf;
    tt_math_erfc = erfc;
    tt_math_exp = f64::exp;
    tt_math_exp2 = f64::exp2;
    tt_math_expm1 = f64::exp_m1;
    tt_math_log = f64::ln;
    tt_math_log10 = f64::log10;
    tt_math_log1p = f64::ln_1p;
    tt_math_log2 = f64::log2;
    tt_math_sin = f64::sin;
    tt_math_sinh = f64::sinh;
    tt_math_tan = f64::tan;
    tt_math_tanh = f64::tanh;
}

of_two! {
    tt_math_atan2 = f64::atan2;
    tt_math_hypot = f64::hypot;
    tt_math_nextafter = nextafter;
    tt_math_remainder = remainder;
}

#[unsafe(no_mangle)]
extern "C" fn tt_math_ldexp(_state: &mut State, x: f64, power: i64) -> f64 {
    ldexp(x, i32::try_from(power).unwrap_or(0))
}
