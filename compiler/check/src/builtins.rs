use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Literal, Name};
use types::{ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::displays::Step;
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
    Len,
    Str,
    Repr,
    Named(&'static str),
    Hash,
    Copy,
    Show,
    Same,
    ClassName,
}

const NAMED: [(&str, Builtin); 24] = [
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
    ("len", Builtin::Len),
    ("str", Builtin::Str),
    ("repr", Builtin::Repr),
    ("ord", Builtin::Named("ord_str")),
    ("chr", Builtin::Named("chr_int")),
    ("hex", Builtin::Named("hex_int")),
    ("bin", Builtin::Named("bin_int")),
    ("oct", Builtin::Named("oct_int")),
    ("raw_hash", Builtin::Hash),
    ("hash", Builtin::Hash),
    ("raw_copy", Builtin::Copy),
    ("raw_show", Builtin::Show),
    ("raw_same", Builtin::Same),
    ("raw_name", Builtin::ClassName),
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
            (Builtin::Int, [text, base]) => self.library("str_to_int", vec![*text, *base], span),
            (Builtin::Int | Builtin::Float | Builtin::Str | Builtin::Bool, []) => self.emptied(known, span),
            (Builtin::Same, [left, right]) => self.same_or_equal(*left, *right, span),
            (Builtin::Show, [value, maker]) => self.shows(*value, *maker, span),
            (_, [value]) => self.of_one(known, name, *value, span),
            _ => self.miscounted(name, made.len(), span),
        }
    }

    pub(crate) fn miscounted<T>(&mut self, name: &str, count: usize, span: Span) -> Checked<T> {
        let text = format!("`{name}` does not take {count} argument(s) here");
        self.fail(Code::InvalidArguments, span, text)
    }

    pub(crate) fn of_one(
        &mut self,
        known: Builtin,
        name: &str,
        value: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        let is_number = matches!(known, Builtin::Int | Builtin::Float | Builtin::Bool | Builtin::Len);
        let is_named = matches!(known, Builtin::Named(_) | Builtin::Abs | Builtin::Round);
        let value = if is_number || is_named { self.plain(value)? } else { value };
        match known {
            Builtin::Int => self.made_int(value, span),
            Builtin::Float => self.made_float(value, span),
            Builtin::Bool => self.truth(value),
            Builtin::Abs | Builtin::Round => self.by_type(name, &[value], span),
            Builtin::Named(func) => self.of_library(func, name, value, span),
            Builtin::Len => self.length(value, span),
            Builtin::Str => self.shown_text(value, span),
            Builtin::Repr => self.repr_text(value, span),
            Builtin::Hash => self.hash(value, span),
            Builtin::ClassName => self.class_name(value, span),
            Builtin::Copy => Ok(self.copied(value, span)),
            _ => self.miscounted(name, 1, span),
        }
    }

    fn copied(&mut self, value: ExprId, span: Span) -> ExprId {
        let value = match self.tree[value].kind {
            ExprKind::Member(raw) if matches!(self.of(raw), Type::Lent(_)) => raw,
            _ => value,
        };
        self.add(ExprKind::Copy(value), self.of(value), span)
    }

    fn of_library(&mut self, func: &str, name: &str, value: ExprId, span: Span) -> Checked<ExprId> {
        let wanted = if func.ends_with("str") { Type::Str } else { Type::Int };
        match self.fitted(value, &wanted) {
            Some(value) => self.library(func, vec![value], span),
            None => self.refused(name, value, span),
        }
    }

    fn class_name(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let class = self.of(value).class().ok_or(Failed)?;
        let name = self.world.classes[class].name.clone();
        Ok(self.text_literal(&name, span))
    }

    fn emptied(&mut self, known: Builtin, span: Span) -> Checked<ExprId> {
        let empty = match known {
            Builtin::Int => Literal::Int(0),
            Builtin::Float => Literal::Float(0.0),
            Builtin::Bool => Literal::Bool(false),
            _ => Literal::Str(Name::from("")),
        };
        self.literal(&empty, span)
    }

    fn length(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(value);
        if let Type::Tuple(all) = &of {
            let long = i64::try_from(all.len()).map_err(|_| Failed)?;
            return Ok(self.literal_int(long, span));
        }
        if of == Type::Str {
            return self.library("raw_text_letters", vec![value], span);
        }
        match self.method_of(value, "__len__") {
            Some(func) => {
                let long = self.send(func, value, Vec::new(), span)?;
                if self.world.func(func).scope.unit > 0 {
                    return Ok(long);
                }
                self.library("checked_length", vec![long], span)
            }
            None if of.members().contains(&Type::None) => self.may_be_none("take its length", value, span),
            None => self.refused("len", value, span),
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
            Type::Str => {
                let base = self.literal_int(10, span);
                self.library("str_to_int", vec![value, base], span)
            }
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
            Type::Str => self.library("str_to_float", vec![value], span),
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
        if of.class().is_some() || matches!(of, Type::Tuple(_)) {
            let steps = values.iter().map(|value| Step::of(*value)).collect();
            let list = self.filled(ast::Many::List, steps, Vec::new(), span)?;
            return self.best_in(list, name, (None, None), span);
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
        self.printed(made?, options?, span)
    }

    pub(crate) fn printed(
        &mut self,
        values: Vec<ExprId>,
        options: Vec<(Name, ExprId)>,
        span: Span,
    ) -> Checked<ExprId> {
        let count = values.len();
        let mut kept = Vec::new();
        let mut reads = Vec::new();
        for value in values.into_iter().chain(options.iter().map(|(_, value)| *value)) {
            let (local, read) = self.lent(value);
            kept.push((local, value));
            reads.push(read);
        }
        let named = reads.split_off(count);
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
        let of = self.of(value);
        if matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
            return self.library(&format!("write_{of}"), vec![value], span);
        }
        let text = self.shown_text(value, span)?;
        self.library("write_str", vec![text], span)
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
