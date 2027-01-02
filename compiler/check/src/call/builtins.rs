use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name};
use types::{ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::name::builtins::{Builtin, NAMED};
use declare::name::names::{Helper, functions, methods};

pub(crate) fn names() -> impl Iterator<Item = &'static str> {
    NAMED.iter().map(|(name, _)| *name)
}

impl FnCx<'_, '_> {
    pub(super) fn builtin(
        &mut self,
        known: Builtin,
        name: &str,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        if let Some(done) = self.by_shape(known, call, span) {
            return done;
        }
        let made = match (known, call.args.as_slice()) {
            (Builtin::Str, [only]) => vec![self.expr_shown(*only)?],
            (Builtin::Anext, [only]) => vec![self.iterating(*only)?],
            _ => self.all(&call.args, Self::expr)?,
        };
        match (known, made.as_slice()) {
            (Builtin::Pow, [base, power]) => self.combined(ast::Binary::Pow, *base, *power, span),
            (Builtin::Divmod, [left, right]) => self.divided(*left, *right, span),
            (Builtin::Best, [_, _, ..]) => self.best(name, &made, span),
            (Builtin::Round, [value, digits]) => self.rounded(*value, *digits, span),
            (Builtin::Int, [text, base]) => self.int_by_base(*text, *base, span),
            (Builtin::Int | Builtin::Float | Builtin::Str | Builtin::Bool, []) => self.emptied(known, span),
            (Builtin::Same, [left, right]) => self.same_or_equal(*left, *right, span),
            (Builtin::Show, [value, maker]) => self.shows(*value, *maker, span),
            (Builtin::Visit, [visitor, value]) => self.visits(*visitor, *value, span),
            (Builtin::Fields, [visitor, value]) => self.visits_fields(*visitor, *value, span),
            (Builtin::CallNamed, [own, start, name]) => self.call_named(*own, (*start, *name), span),
            (Builtin::Take, [reader, holder]) => self.raw_taken(*reader, *holder, span),
            (Builtin::Read, _) => self.raw_read(&made),
            (Builtin::Object, [value]) => self.package_shown(*value).ok_or(Failed),
            (Builtin::Typed, _) => self.raw_typed(&made),
            (Builtin::Member, [of, value]) => self.bits_of(*of, *value, span),
            (Builtin::Members, [of]) => self.members_shown(*of, span),
            (_, [value]) => self.of_one(known, name, *value, span),
            _ => self.miscounted(name, made.len(), span),
        }
    }

    fn by_shape(&mut self, known: Builtin, call: &ast::Call, span: Span) -> Option<Checked<ExprId>> {
        Some(match (known, call.args.as_slice()) {
            (Builtin::Print, _) => self.print(call, span),
            (Builtin::Format, _) => self.format_call(call, span),
            (Builtin::Range, _) => {
                self.fail(Code::InvalidCall, span, "range(...) can only be used in a for loop")
            }
            (Builtin::Len, [items]) => {
                let Ast::Call(inner) = &self.exprs[*items].kind else {
                    return None;
                };
                if self.is_builtin(inner.callee, "range") {
                    return Some(self.range_length(&inner.args, span));
                }
                let (made, _) = self.view_behind(*items).ok()??;
                self.length(made, span)
            }
            (Builtin::Str, [bytes, rest @ ..]) if !rest.is_empty() => self.decoded(*bytes, rest, call, span),
            (Builtin::Pow, [_, _, _]) => self
                .numbers("pow", &call.args)
                .and_then(|args| self.library(functions::INT_POW_MOD, args, span)),
            _ => return self.by_library(known, &call.args, span),
        })
    }

    fn by_library(&mut self, known: Builtin, args: &[ast::ExprId], span: Span) -> Option<Checked<ExprId>> {
        match (known, args) {
            (Builtin::Shares, [items]) => Some(self.shares_items(*items, span)),
            (Builtin::Orders, [value]) => Some(self.expr(*value).map(|made| {
                let of = self.of(made);
                self.truth_of(self.world.has_order(&of), span)
            })),
            (Builtin::Lacks, [text, help, of @ ..]) => Some(self.lacks((*text, *help), of.first(), span)),
            _ => None,
        }
    }

    fn shares_items(&mut self, items: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.expr(items)?;
        let Type::Raw(of) = self.of(made) else { return Err(Failed) };
        Ok(self.truth_of(self.world.classes.is_shared(&of), span))
    }

    fn lacks(
        &mut self,
        (text, help): (ast::ExprId, ast::ExprId),
        of: Option<&ast::ExprId>,
        span: Span,
    ) -> Checked<ExprId> {
        let mut text = self.literal_text(text).unwrap_or_default().to_owned();
        if let Some(of) = of {
            let made = self.expr(*of)?;
            if self.of(made) == Type::Never {
                return self.literal(&ast::Literal::None, span);
            }
            text = text.replace("{}", &self.of(made).to_string());
        }
        let help = self.literal_text(help).unwrap_or_default().to_owned();
        self.fail_with(Code::UnsupportedSyntax, span, text, Fix::help(help))
    }

    fn decoded(
        &mut self,
        bytes: ast::ExprId,
        rest: &[ast::ExprId],
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let made = self.expr(bytes)?;
        let given = ast::Call { callee: call.callee, args: rest.to_vec(), keywords: Vec::new() };
        self.sent_to(made, &Name::from("decode"), &given, span)
    }

    fn int_by_base(&mut self, text: ExprId, base: ExprId, span: Span) -> Checked<ExprId> {
        let (base, of) = (self.plain(base)?, self.of(base));
        let Some(base) = self.fitted(base, &Type::Int) else {
            let told = format!("the base of `int` is an int, not {of}");
            return self.fail(Code::InvalidArgumentType, span, told);
        };
        if let Some(func) = self.method_of(text, methods::WHOLE_NUMBER) {
            return self.send(func, text, vec![base], span);
        }
        let (text, of) = (self.plain(text)?, self.of(text));
        let Some(text) = self.fitted(text, &Type::Str) else {
            let told = format!("`int` with a base takes a str or bytes, not {of}");
            return self.fail(Code::InvalidArgumentType, span, told);
        };
        self.library(functions::STR_TO_INT, vec![text, base], span)
    }

    pub(crate) fn miscounted<T>(&mut self, name: &str, count: usize, span: Span) -> Checked<T> {
        let text = format!("`{name}` does not take {count} argument(s) here");
        self.fail(Code::InvalidArguments, span, text)
    }

    pub(super) fn of_one(
        &mut self,
        known: Builtin,
        name: &str,
        value: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        let is_number = matches!(known, Builtin::Int | Builtin::Float | Builtin::Bool | Builtin::Len);
        let is_named = matches!(known, Builtin::Named(_) | Builtin::Abs | Builtin::Round);
        let value = if is_number || is_named { self.plain(value)? } else { value };
        if is_number && known != Builtin::Bool && self.is_open_union(&self.of(value)) {
            return self.by_member(value, span, |cx, one| cx.of_one(known, name, one, span));
        }
        match known {
            Builtin::Int => self.made_int(value, span),
            Builtin::Float => self.made_float(value, span),
            Builtin::Bool => self.truth(value),
            Builtin::Abs | Builtin::Round => self.by_type(name, &[value], span),
            Builtin::Named(functions::ORD_STR) if self.method_of(value, methods::ONLY_BYTE).is_some() => {
                self.part_of(value, methods::ONLY_BYTE, Vec::new(), span)
            }
            Builtin::Named(functions::ORD_STR) if let Some(number) = self.letter_written(value) => {
                Ok(self.literal_int(number, span))
            }
            Builtin::Named(func) => self.of_library(func, name, value, span),
            Builtin::Len => self.length(value, span),
            Builtin::Str => self.shown_text(value, span),
            Builtin::Repr => self.repr_text(value, span),
            Builtin::Ascii => self.ascii(value, span),
            Builtin::Hash => self.hash(value, span),
            Builtin::ClassName => self.class_name(value, span),
            Builtin::Callable => self.callable_told(value, span),
            Builtin::Copy => Ok(self.copied(value, span)),
            Builtin::Anext => self.refused(name, value, span),
            _ => self.miscounted(name, 1, span),
        }
    }

    fn callable_told(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let is_called =
            matches!(self.of(value), Type::Func(_)) || self.method_of(value, "__call__").is_some();
        let told = self.truth_of(is_called, span);
        Ok(self.after_made(value, told, span))
    }

    pub(crate) fn copied(&mut self, value: ExprId, span: Span) -> ExprId {
        let value = match self.tree[value].kind {
            ExprKind::Member(raw) if self.of(raw).lent().is_some() => raw,
            _ => value,
        };
        self.add(ExprKind::Copy(value), self.of(value), span)
    }

    fn of_library(&mut self, func: Helper, name: &str, value: ExprId, span: Span) -> Checked<ExprId> {
        let wanted = if func.text().ends_with("str") { Type::Str } else { Type::Int };
        match self.fitted(value, &wanted) {
            Some(value) => self.library(func, vec![value], span),
            None => self.refused(name, value, span),
        }
    }

    fn class_name(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        if let Type::Raw(of) = self.of(value) {
            let name = self.static_name(&of);
            return Ok(self.text_literal(&name, span));
        }
        let class = self.of(value).class().ok_or(Failed)?;
        if self.world.func_type(&self.of(value)).is_some() {
            return Ok(self.running_name(class, value, span));
        }
        let name = self.world.python_name(self.world.infos[large(class.0)].decl);
        Ok(self.text_literal(&name, span))
    }

    pub(super) fn emptied(&mut self, known: Builtin, span: Span) -> Checked<ExprId> {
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
        if let Some(all) = self.world.sides_of(&of) {
            let long = i64::try_from(all.len()).map_err(|_| Failed)?;
            let long = self.literal_int(long, span);
            return Ok(self.after_made(value, long, span));
        }
        if of == Type::Str {
            return self.library(functions::RAW_TEXT_LETTERS, vec![value], span);
        }
        if let Some(count) = self.key_told(value, functions::KEY_COUNT, span)? {
            return Ok(count);
        }
        match self.method_of(value, "__len__") {
            Some(func) => {
                let long = self.send(func, value, Vec::new(), span)?;
                if !self.world.func(func).scope.in_program() {
                    return Ok(long);
                }
                self.library(functions::CHECKED_LENGTH, vec![long], span)
            }
            None if of.members().contains(&Type::None) => self.may_be_none("take its length", value, span),
            None => self.refused("len", value, span),
        }
    }

    pub(crate) fn refused(&mut self, name: &str, value: ExprId, span: Span) -> Checked<ExprId> {
        if let Some(done) = self.asked_object(name, value, span)? {
            return Ok(done);
        }
        let text = format!("`{name}` does not take {}", self.tree[value].of);
        let fix = self.raising_form(value);
        self.fail_near(Code::InvalidArgumentType, span, text, fix)
    }

    fn made_int(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        match self.tree[value].of {
            Type::Int => Ok(value),
            Type::Bool => Ok(self.add(ExprKind::Convert(value), Type::Int, span)),
            Type::Float => self.library(functions::FLOAT_TO_INT, vec![value], span),
            Type::Str => {
                let base = self.literal_int(10, span);
                self.library(functions::STR_TO_INT, vec![value, base], span)
            }
            _ => self.by_special("__int__", "int", value, span),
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
            Type::Str => self.library(functions::STR_TO_FLOAT, vec![value], span),
            _ => self.by_special("__float__", "float", value, span),
        }
    }

    fn by_special(&mut self, method: &str, name: &str, value: ExprId, span: Span) -> Checked<ExprId> {
        match self.method_of(value, method) {
            Some(func) => self.send(func, value, Vec::new(), span),
            None => self.refused(name, value, span),
        }
    }

    fn by_type(&mut self, name: &str, args: &[ExprId], span: Span) -> Checked<ExprId> {
        let Some(first) = args.first() else {
            return Err(Failed);
        };
        let of = self.tree[*first].of.clone();
        if of.is_number() {
            return self.library_called(&format!("{of}_{name}"), args.to_vec(), span);
        }
        self.refused(name, *first, span)
    }

    fn rounded(&mut self, value: ExprId, digits: ExprId, span: Span) -> Checked<ExprId> {
        if self.tree[digits].of != Type::Int {
            return self.refused("round", digits, span);
        }
        if let Some(made) = self.sent_one(value, "__round__", digits, span)? {
            return Ok(made);
        }
        self.by_type("round_to", &[value, digits], span)
    }

    pub(super) fn best(&mut self, name: &str, values: &[ExprId], span: Span) -> Checked<ExprId> {
        let Some((first, rest)) = values.split_first() else {
            return Err(Failed);
        };
        let of = self.tree[*first].of.clone();
        for value in rest {
            let got = self.tree[*value].of.clone();
            if got != of {
                let text = format!("`{name}` of {of} and {got} gives one or the other, which is no one type");
                let fix = Fix::help("give every value one type, as `2.0` in place of `2` beside a float");
                return self.fail_with(Code::InvalidArgumentType, span, text, fix);
            }
        }
        if of.class().is_some() || matches!(of, Type::Tuple(_) | Type::Str) {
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
}
