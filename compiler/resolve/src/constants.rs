use types::syntax::diagnostics::{Code, Diagnostic, Span};
use types::syntax::{Binary, ExprId, ExprKind, Literal, Unary};

use crate::Folded;

type Answer = Result<Literal, Diagnostic>;

pub fn fold(cx: &Folded, id: ExprId) -> Answer {
    let found = folded(cx, id);
    let is_wide = found.as_ref().is_err_and(|wrong| wrong.code == Code::IntegerOverflow);
    match wide(cx, id).filter(|_| is_wide).map(i64::try_from) {
        Some(Ok(small)) => Ok(Literal::Int(small)),
        _ => found,
    }
}

fn folded(cx: &Folded, id: ExprId) -> Answer {
    let expr = &cx.exprs[id];
    let found = match &expr.kind {
        ExprKind::Literal(Literal::HugeInt) => Err(Wrong::TooBig),
        ExprKind::Literal(Literal::Bytes(_)) => Err(Wrong::Shape),
        ExprKind::Literal(value) => Ok(value.clone()),
        ExprKind::Name(name) => (cx.names)(name).ok_or(Wrong::Shape),
        ExprKind::Unary(op, of) => unary(*op, &fold(cx, *of)?),
        ExprKind::Binary(op, left, right) => {
            binary(*op, &fold_or_huge(cx, *left)?, &fold_or_huge(cx, *right)?)
        }
        _ => Err(Wrong::Shape),
    };
    found.map_err(|wrong| wrong.told(expr.span, cx.allowed))
}

fn wide(cx: &Folded, id: ExprId) -> Option<i128> {
    match &cx.exprs[id].kind {
        ExprKind::Literal(Literal::Int(n)) => Some(i128::from(*n)),
        ExprKind::Name(name) => match (cx.names)(name)? {
            Literal::Int(n) => Some(i128::from(n)),
            _ => None,
        },
        ExprKind::Unary(Unary::Neg, of) => wide(cx, *of)?.checked_neg(),
        ExprKind::Binary(op, left, right) => {
            let (a, b) = (wide(cx, *left)?, wide(cx, *right)?);
            match op {
                Binary::Add => a.checked_add(b),
                Binary::Sub => a.checked_sub(b),
                Binary::Mul => a.checked_mul(b),
                Binary::FloorDiv if b > 0 => a.checked_div_euclid(b),
                Binary::Mod if b > 0 => a.checked_rem_euclid(b),
                Binary::Pow => a.checked_pow(u32::try_from(b).ok()?),
                Binary::LeftShift => a.checked_mul(2_i128.checked_pow(u32::try_from(b).ok()?)?),
                _ => None,
            }
        }
        _ => None,
    }
}

fn fold_or_huge(cx: &Folded, id: ExprId) -> Answer {
    match fold(cx, id) {
        Err(found) if found.code == Code::IntegerOverflow => Ok(Literal::HugeInt),
        other => other,
    }
}

enum Wrong {
    TooBig,
    Shape,
    Complex,
    Raises(&'static str),
}

impl Wrong {
    fn told(&self, span: Span, allowed: &str) -> Diagnostic {
        let (code, text) = match self {
            Self::TooBig => (Code::IntegerOverflow, "integer result does not fit in 64 bits".to_owned()),
            Self::Shape => (Code::InvalidConstant, allowed.to_owned()),
            Self::Complex => (
                Code::InvalidConstant,
                "this constant is a complex number, which typethon does not have".to_owned(),
            ),
            Self::Raises(what) => (Code::InvalidConstant, format!("evaluating this constant raises {what}")),
        };
        Diagnostic::new(code, span, text)
    }
}

const INT_BY_ZERO: Wrong = Wrong::Raises("ZeroDivisionError in CPython: integer division or modulo by zero");
const FLOAT_BY_ZERO: Wrong = Wrong::Raises("ZeroDivisionError in CPython: float division by zero");
const TOO_LARGE: Wrong = Wrong::Raises("OverflowError in CPython: int too large to convert to float");

fn unary(op: Unary, of: &Literal) -> Result<Literal, Wrong> {
    match (op, of) {
        (Unary::Neg, Literal::Int(n)) => int(n.checked_neg()),
        (Unary::Neg, Literal::Float(x)) => Ok(Literal::Float(-x)),
        (Unary::Pos, Literal::Int(_) | Literal::Float(_)) => Ok(of.clone()),
        (Unary::Invert, Literal::Int(n)) => Ok(Literal::Int(!n)),
        (Unary::Not, Literal::Bool(b)) => Ok(Literal::Bool(!b)),
        _ => Err(Wrong::Shape),
    }
}

fn int(n: Option<i64>) -> Result<Literal, Wrong> {
    n.map(Literal::Int).ok_or(Wrong::TooBig)
}

fn binary(op: Binary, left: &Literal, right: &Literal) -> Result<Literal, Wrong> {
    match (left, right) {
        (Literal::Int(a), Literal::Int(b)) => ints(op, *a, *b),
        (Literal::Bool(a), Literal::Bool(b)) => bools(op, *a, *b),
        (Literal::Str(a), Literal::Str(b)) if op == Binary::Add => Ok(Literal::Str(format!("{a}{b}").into())),
        (Literal::HugeInt, Literal::Float(_)) | (Literal::Float(_), Literal::HugeInt) => Err(TOO_LARGE),
        (Literal::HugeInt, _) | (_, Literal::HugeInt) => Err(Wrong::TooBig),
        _ => match (number(left), number(right)) {
            (Some(a), Some(b)) => floats(op, a, b),
            _ => Err(Wrong::Shape),
        },
    }
}

fn number(value: &Literal) -> Option<f64> {
    match value {
        Literal::Float(x) => Some(*x),
        Literal::Int(n) => n.to_string().parse().ok(),
        _ => None,
    }
}

fn bools(op: Binary, a: bool, b: bool) -> Result<Literal, Wrong> {
    match op {
        Binary::BitAnd => Ok(Literal::Bool(a & b)),
        Binary::BitOr => Ok(Literal::Bool(a | b)),
        Binary::BitXor => Ok(Literal::Bool(a ^ b)),
        _ => Err(Wrong::Shape),
    }
}

fn ints(op: Binary, a: i64, b: i64) -> Result<Literal, Wrong> {
    match op {
        Binary::Add => int(a.checked_add(b)),
        Binary::Sub => int(a.checked_sub(b)),
        Binary::Mul => int(a.checked_mul(b)),
        Binary::BitAnd => Ok(Literal::Int(a & b)),
        Binary::BitOr => Ok(Literal::Int(a | b)),
        Binary::BitXor => Ok(Literal::Int(a ^ b)),
        Binary::Div | Binary::FloorDiv | Binary::Mod if b == 0 => Err(if op == Binary::Div {
            Wrong::Raises("ZeroDivisionError in CPython: division by zero")
        } else {
            INT_BY_ZERO
        }),
        Binary::Div => quotient(a, b),
        Binary::FloorDiv => {
            int(a.checked_div_euclid(b).map(|q| if b < 0 && a.rem_euclid(b) != 0 { q - 1 } else { q }))
        }
        Binary::Mod => Ok(Literal::Int(
            a.wrapping_rem(b).wrapping_add(if (a.wrapping_rem(b) ^ b) < 0 && a.wrapping_rem(b) != 0 {
                b
            } else {
                0
            }),
        )),
        Binary::Pow => power(a, b),
        Binary::LeftShift | Binary::RightShift => shift(op, a, b),
        Binary::MatMul => Err(Wrong::Shape),
    }
}

fn quotient(a: i64, b: i64) -> Result<Literal, Wrong> {
    let exact = 1_i64 << 53;
    let small = a.unsigned_abs() <= exact.unsigned_abs() && b.unsigned_abs() <= exact.unsigned_abs();
    match (number(&Literal::Int(a)), number(&Literal::Int(b))) {
        (Some(x), Some(y)) if small => Ok(Literal::Float(x / y)),
        _ => Err(Wrong::Shape),
    }
}

fn power(a: i64, b: i64) -> Result<Literal, Wrong> {
    if b < 0 {
        return match (number(&Literal::Int(a)), number(&Literal::Int(b))) {
            (Some(x), Some(y)) => floats(Binary::Pow, x, y),
            _ => Err(Wrong::Shape),
        };
    }
    match (a, u32::try_from(b)) {
        (0 | 1, _) => Ok(Literal::Int(if b == 0 { 1 } else { a })),
        (-1, _) => Ok(Literal::Int(if b % 2 == 0 { 1 } else { -1 })),
        (_, Ok(b)) => int(a.checked_pow(b)),
        _ => Err(Wrong::TooBig),
    }
}

fn shift(op: Binary, a: i64, b: i64) -> Result<Literal, Wrong> {
    let Ok(by) = u32::try_from(b.clamp(-1, 64)) else {
        return Err(Wrong::Raises("ValueError in CPython: negative shift count"));
    };
    if op == Binary::RightShift {
        return Ok(Literal::Int(a >> by.min(63)));
    }
    let moved = a.checked_shl(by).filter(|moved| moved >> by == a);
    int(if a == 0 { Some(0) } else { moved })
}

fn floats(op: Binary, a: f64, b: f64) -> Result<Literal, Wrong> {
    let divides = matches!(op, Binary::Div | Binary::FloorDiv | Binary::Mod);
    if divides && b == 0.0 {
        return Err(FLOAT_BY_ZERO);
    }
    let found = match op {
        Binary::Add => a + b,
        Binary::Sub => a - b,
        Binary::Mul => a * b,
        Binary::Div => a / b,
        Binary::Pow => return float_power(a, b),
        _ => return Err(Wrong::Shape),
    };
    Ok(Literal::Float(found))
}

fn float_power(a: f64, b: f64) -> Result<Literal, Wrong> {
    if a == 0.0 && b < 0.0 {
        return Err(Wrong::Raises("ZeroDivisionError in CPython: 0.0 cannot be raised to a negative power"));
    }
    if a < 0.0 && b.fract() != 0.0 {
        return Err(Wrong::Complex);
    }
    let found = a.powf(b);
    if a.is_finite() && b.is_finite() && !found.is_finite() {
        return Err(Wrong::Raises("OverflowError in CPython: (34, 'Result too large')"));
    }
    Ok(Literal::Float(found))
}
