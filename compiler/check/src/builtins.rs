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
        let options = self.options(call, span);
        let (values, options) = (made?, options?);
        let mut kept = Vec::new();
        let mut reads = Vec::new();
        for value in values.into_iter().chain(options.iter().map(|(_, value)| *value)) {
            let (local, read) = self.kept(value);
            kept.push((local, value));
            reads.push(read);
        }
        let named = reads.split_off(call.args.len());
        let read =
            |name: &str| options.iter().zip(&named).find(|((n, _), _)| **n == *name).map(|(_, read)| *read);
        let (between, end, flush) = (read("sep"), read("end"), read("flush"));
        let mut writes = Vec::new();
        for (at, value) in reads.into_iter().enumerate() {
            if at > 0 {
                writes.push(self.separator(between, " ", span)?);
            }
            writes.push(self.written(value, span)?);
        }
        writes.push(self.separator(end, "\n", span)?);
        if let Some(flush) = flush {
            let test = self.truth(flush)?;
            let done = self.library("flush_output", Vec::new(), span)?;
            let nothing = self.literal(&Literal::None, span)?;
            writes.push(self.add(ExprKind::Choice(test, done, nothing), Type::None, span));
        }
        let all = self.add(ExprKind::Then(writes), Type::None, span);
        Ok(kept.into_iter().rev().fold(all, |inner, (local, value)| {
            self.add(ExprKind::Set(local, value, inner), Type::None, span)
        }))
    }

    fn separator(&mut self, given: Option<ExprId>, other: &str, span: Span) -> Checked<ExprId> {
        let value = match given {
            Some(value) => value,
            None => self.literal(&Literal::Str(Name::from(other)), span)?,
        };
        self.written(value, span)
    }

    fn written(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.tree[value].of.clone();
        match of {
            Type::None | Type::Unknown => self.unsupported("a value that is None in `print`", span),
            _ => self.library(&format!("write_{of}"), vec![value], span),
        }
    }

    fn options(&mut self, call: &ast::Call, span: Span) -> Checked<Vec<(Name, ExprId)>> {
        let mut found: Vec<(Name, ExprId)> = Vec::new();
        for keyword in &call.keywords {
            let name = keyword.name.clone().unwrap_or(Name::from(""));
            let known = matches!(&*name, "sep" | "end" | "flush" | "file");
            if !known || found.iter().any(|(other, _)| *other == name) {
                let text = "`print` takes the keywords `sep`, `end`, `file`, `flush`, once each";
                return self.fail(Code::InvalidArguments, span, text);
            }
            if &*name == "file" {
                return self.unsupported("the `file` of `print`", span);
            }
            let made = self.expr(keyword.value)?;
            let of = self.tree[made].of.clone();
            if &*name != "flush" && of != Type::Str {
                let text = format!("`{name}` of `print` must be str, got {of}");
                return self.fail(Code::InvalidArgumentType, self.exprs[keyword.value].span, text);
            }
            found.push((name, made));
        }
        Ok(found)
    }
}
