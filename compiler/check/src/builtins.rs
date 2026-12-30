use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Literal, Name};
use types::{ExprId, ExprKind, Type};

use crate::stmts::FnCx;
use crate::{Checked, Failed};

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Builtin {
    Print,
    Range,
    Int,
    Float,
    Bool,
    Abs,
    Best,
    Round,
    Pow,
}

const NAMED: [(&str, Builtin); 10] = [
    ("print", Builtin::Print),
    ("range", Builtin::Range),
    ("int", Builtin::Int),
    ("float", Builtin::Float),
    ("bool", Builtin::Bool),
    ("abs", Builtin::Abs),
    ("min", Builtin::Best),
    ("max", Builtin::Best),
    ("round", Builtin::Round),
    ("pow", Builtin::Pow),
];

pub(crate) fn builtin(name: &str) -> Option<Builtin> {
    NAMED.iter().find(|(known, _)| *known == name).map(|(_, builtin)| *builtin)
}

impl FnCx<'_, '_> {
    pub(crate) fn builtin(
        &mut self,
        known: Builtin,
        name: &str,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        if known == Builtin::Print {
            return self.print(call, span);
        }
        if known == Builtin::Range {
            return self.fail(Code::InvalidCall, span, "range(...) can only be used in a for loop");
        }
        if known == Builtin::Pow && call.args.len() == 3 {
            let args = self.numbers("pow", &call.args)?;
            return self.library("int_pow_mod", args, span);
        }
        let made = self.all(&call.args, Self::expr)?;
        match (known, made.as_slice()) {
            (Builtin::Pow, [base, power]) => self.combined(ast::Binary::Pow, *base, *power, span),
            (Builtin::Best, [_, _, ..]) => self.best(name, &made, span),
            (Builtin::Round, [value, digits]) => self.rounded(*value, *digits, span),
            (_, [value]) => self.of_one(known, name, *value, span),
            _ => self.miscounted(name, made.len(), span),
        }
    }

    fn miscounted(&mut self, name: &str, count: usize, span: Span) -> Checked<ExprId> {
        let text = format!("`{name}` does not take {count} argument(s) here");
        self.fail(Code::InvalidArguments, span, text)
    }

    fn of_one(&mut self, known: Builtin, name: &str, value: ExprId, span: Span) -> Checked<ExprId> {
        match known {
            Builtin::Int => self.made_int(value, span),
            Builtin::Float => self.made_float(value, span),
            Builtin::Bool => self.truth(value),
            Builtin::Abs | Builtin::Round => self.by_type(name, &[value], span),
            _ => self.miscounted(name, 1, span),
        }
    }

    fn refused(&mut self, name: &str, value: ExprId, span: Span) -> Checked<ExprId> {
        let text = format!("`{name}` does not take {}", self.tree[value].of);
        self.fail(Code::InvalidArgumentType, span, text)
    }

    fn made_int(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        match self.tree[value].of {
            Type::Int => Ok(value),
            Type::Bool => Ok(self.add(ExprKind::Convert(value), Type::Int, span)),
            Type::Float => self.library("float_to_int", vec![value], span),
            _ => self.refused("int", value, span),
        }
    }

    fn made_float(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        match self.tree[value].of {
            Type::Float => Ok(value),
            Type::Int => Ok(self.widened(value, &Type::Float)),
            Type::Bool => {
                let whole = self.add(ExprKind::Convert(value), Type::Int, span);
                Ok(self.widened(whole, &Type::Float))
            }
            _ => self.refused("float", value, span),
        }
    }

    fn by_type(&mut self, name: &str, args: &[ExprId], span: Span) -> Checked<ExprId> {
        let Some(first) = args.first() else {
            return Err(Failed);
        };
        let of = self.tree[*first].of.clone();
        if of.is_number() {
            return self.library(&format!("{of}_{name}"), args.to_vec(), span);
        }
        self.refused(name, *first, span)
    }

    fn rounded(&mut self, value: ExprId, digits: ExprId, span: Span) -> Checked<ExprId> {
        if self.tree[digits].of != Type::Int {
            return self.refused("round", digits, span);
        }
        self.by_type("round_to", &[value, digits], span)
    }

    fn best(&mut self, name: &str, values: &[ExprId], span: Span) -> Checked<ExprId> {
        let Some((first, rest)) = values.split_first() else {
            return Err(Failed);
        };
        let of = self.tree[*first].of.clone();
        for value in rest {
            let got = self.tree[*value].of.clone();
            if got != of {
                let text = format!("`{name}` does not take {of} and {got}");
                let fix = Fix::help("give every value one type");
                return self.fail_with(Code::InvalidArgumentType, span, text, fix);
            }
        }
        let mut best = *first;
        for value in rest {
            best = self.by_type(name, &[best, *value], span)?;
        }
        Ok(best)
    }

    fn print(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let made = self.all(&call.args, Self::expr);
        let between = self.option(call, "sep", " ", span);
        let end = self.option(call, "end", "\n", span);
        let flush = self.flushed(call, span);
        let values = made?;
        let (between, end, flush) = (between?, end?, flush?);
        let mut kept = Vec::new();
        let mut steps = Vec::new();
        for (at, value) in values.into_iter().chain([between, end]).enumerate() {
            let (local, read) = self.kept(value);
            kept.push((local, value));
            steps.push((at, read));
        }
        let (Some((_, end)), Some((_, between))) = (steps.pop(), steps.pop()) else {
            return Err(Failed);
        };
        let mut writes = Vec::new();
        for (at, value) in steps {
            if at > 0 {
                writes.push(self.written(between, span)?);
            }
            writes.push(self.written(value, span)?);
        }
        writes.push(self.written(end, span)?);
        if flush {
            writes.push(self.library("flush_output", Vec::new(), span)?);
        }
        let all = self.add(ExprKind::Then(writes), Type::None, span);
        Ok(kept.into_iter().rev().fold(all, |inner, (local, value)| {
            self.add(ExprKind::Set(local, value, inner), Type::None, span)
        }))
    }

    fn written(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.tree[value].of.clone();
        match of {
            Type::None | Type::Unknown => self.unsupported("a value that is None in `print`", span),
            _ => self.library(&format!("write_{of}"), vec![value], span),
        }
    }

    fn option(&mut self, call: &ast::Call, name: &str, other: &str, span: Span) -> Checked<ExprId> {
        let Some(given) = call.keywords.iter().find(|k| k.name.as_deref() == Some(name)) else {
            return self.literal(&Literal::Str(Name::from(other)), span);
        };
        let made = self.expr(given.value)?;
        if self.tree[made].of == Type::Str {
            return Ok(made);
        }
        let text = format!("`{name}` of `print` must be str, got {}", self.tree[made].of);
        self.fail(Code::InvalidArgumentType, self.exprs[given.value].span, text)
    }

    fn flushed(&mut self, call: &ast::Call, span: Span) -> Checked<bool> {
        let mut flush = false;
        for (at, keyword) in call.keywords.iter().enumerate() {
            let twice = call.keywords[..at].iter().any(|k| k.name == keyword.name);
            match keyword.name.as_deref() {
                Some("sep" | "end") if !twice => {}
                Some("flush") if !twice => {
                    flush =
                        matches!(self.exprs[keyword.value].kind, ast::ExprKind::Literal(Literal::Bool(true)));
                }
                Some("file") if !twice => return self.unsupported("the `file` of `print`", span),
                _ => {
                    let text = "`print` takes the keywords `sep`, `end`, `file`, `flush`, once each";
                    return self.fail(Code::InvalidArguments, span, text);
                }
            }
        }
        Ok(flush)
    }
}
