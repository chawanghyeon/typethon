use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{Binary, Compare, Literal};
use types::{ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::{Helper, classes, functions};

enum How {
    Plain(Type),
    Library(Helper, Type),
}

fn ints(op: Binary, negative: bool) -> Option<How> {
    Some(match op {
        Binary::MatMul => return None,
        Binary::Div => How::Library(functions::INT_DIV, Type::Float),
        Binary::Pow if negative => How::Library(functions::FLOAT_POW, Type::Float),
        Binary::Pow => How::Library(functions::INT_POW, Type::Int),
        Binary::LeftShift => How::Library(functions::INT_LEFT, Type::Int),
        Binary::RightShift => How::Library(functions::INT_RIGHT, Type::Int),
        _ => How::Plain(Type::Int),
    })
}

fn floats(op: Binary) -> Option<How> {
    Some(match op {
        Binary::Add | Binary::Sub | Binary::Mul | Binary::Div => How::Plain(Type::Float),
        Binary::FloorDiv => How::Library(functions::FLOAT_FLOORDIV, Type::Float),
        Binary::Mod => How::Library(functions::FLOAT_MOD, Type::Float),
        Binary::Pow => How::Library(functions::FLOAT_POW, Type::Float),
        _ => return None,
    })
}

fn how(op: Binary, left: &Type, right: &Type, negative: bool) -> Option<How> {
    match (left, right) {
        (Type::Int, Type::Int) => ints(op, negative),
        (Type::Str, Type::Str) if op == Binary::Add => Some(How::Library(functions::STR_ADD, Type::Str)),
        (Type::Str, Type::Int) if op == Binary::Mul => Some(How::Library(functions::STR_TIMES, Type::Str)),
        (Type::Int, Type::Str) if op == Binary::Mul => Some(How::Library(functions::TIMES_STR, Type::Str)),
        (Type::Bool, Type::Bool) if matches!(op, Binary::BitAnd | Binary::BitOr | Binary::BitXor) => {
            Some(How::Plain(Type::Bool))
        }
        _ if left.is_number() && right.is_number() => floats(op),
        _ => None,
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn combined(
        &mut self,
        op: Binary,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        self.agree(&[left, right])?;
        if self.has_package(left, right) {
            return self.package_combined((op, false), (left, right), span);
        }
        let (left, right) = (self.plain(left)?, self.plain(right)?);
        let (left, right) = self.both_erased(left, right);
        let left = self.loosened(left, &self.of(right)).unwrap_or(left);
        let left = self.as_row(op, left, right)?.unwrap_or(left);
        if let Some(made) =
            self.either_number((left, right), span, |cx, left, right| cx.combined(op, left, right, span))
        {
            return made;
        }
        let (a, b) = (self.tree[left].of.clone(), self.tree[right].of.clone());
        if op == Binary::Add
            && let Some(made) = self.added_to_sum(left, right, span)?
        {
            return Ok(made);
        }
        if let Some(made) = self.by_method(op, left, right, span)? {
            return Ok(made);
        }
        let negative = matches!(self.tree[right].kind, ExprKind::Literal(Literal::Int(n)) if n < 0);
        match how(op, &a, &b, negative) {
            Some(How::Plain(of)) => {
                let (left, right) = (self.widened(left, &of), self.widened(right, &of));
                Ok(self.add(ExprKind::Binary(op, left, right), of, span))
            }
            Some(How::Library(name, of)) => {
                let wanted = if name.text().starts_with("int") { Type::Int } else { of };
                let (left, right) = (self.widened(left, &wanted), self.widened(right, &wanted));
                self.library(name, vec![left, right], span)
            }
            None => self.not_combined(op, (left, right), span),
        }
    }

    fn added_to_sum(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        const TEXTS: [Helper; 3] = [functions::STR_ADD, functions::STR_ADD_3, functions::STR_ADD_4];
        const BYTES: [&str; 3] = ["__add__", "add_3", "add_4"];
        let of = self.of(right);
        let ExprKind::Call(func, args) = &self.tree[left].kind else { return Ok(None) };
        let (func, mut args) = (*func, args.clone());
        if of == Type::Str {
            for two in TEXTS.windows(2) {
                if self.world.library(two[0])? == func {
                    args.push(right);
                    return self.library(two[1], args, span).map(Some);
                }
            }
        } else if self.world.args_as(&of, classes::BYTES).is_some() && self.of(left) == of {
            let two = BYTES.windows(2).find(|two| self.method_of(left, two[0]) == Some(func));
            if let Some(next) = two.and_then(|two| self.method_of(left, two[1])) {
                args.push(right);
                return self.send(next, args[0], args[1..].to_vec(), span).map(Some);
            }
        }
        Ok(None)
    }

    fn as_row(&mut self, op: Binary, left: ExprId, right: ExprId) -> Checked<Option<ExprId>> {
        let (Type::Tuple(parts), by) = (self.of(left), self.of(right)) else {
            return Ok(None);
        };
        let of = match (op, parts.first()) {
            (Binary::Add, _) => self.world.many_of(&by),
            (Binary::Mul, Some(first)) if matches!(by, Type::Int | Type::Bool) => {
                Some(first.clone()).filter(|first| parts.iter().all(|part| part == first))
            }
            _ => None,
        };
        let Some(of) = of else { return Ok(None) };
        let decl = self.world.library_class(classes::TUPLE).ok_or(Failed)?;
        let row = self.world.class_type(decl, vec![of]);
        Ok(self.fitted(left, &row))
    }

    fn not_combined<T>(&mut self, op: Binary, (left, right): (ExprId, ExprId), span: Span) -> Checked<T> {
        if let Some(held) = [left, right].into_iter().find(|held| self.maybe_none(*held).is_some()) {
            return self.is_none_here(held, span);
        }
        let (a, b) = (self.of(left), self.of(right));
        if op == Binary::Mod && a.to_string() == "bytes" {
            let text = "`%` fills a `str`, and here `bytes` has no such operator";
            let help = Fix::help("fill a text and encode it: `(text % value).encode()`");
            return self.fail_with(Code::UnsupportedOperator, span, text, help);
        }
        if a == b {
            return self.fail(Code::UnsupportedOperator, span, format!("unsupported operator for {a}"));
        }
        let text = format!("unsupported operand types {a} and {b}");
        let fix = self.counted(left, right).or_else(|| self.sides_met(left, right));
        let fix = fix.or_else(|| self.typed_side(left, right));
        self.fail_near(Code::UnsupportedOperator, span, text, fix)
    }

    fn counted(&self, left: ExprId, right: ExprId) -> Option<Fix> {
        let is = |id: ExprId, of: &Type| self.tree[id].of == *of;
        let number = |id: ExprId| self.tree[id].of.is_number();
        let flag = match (is(left, &Type::Bool), is(right, &Type::Bool)) {
            (true, false) if number(right) => left,
            (false, true) if number(left) => right,
            _ => return None,
        };
        let span = self.tree[flag].span;
        let edits = vec![
            Edit { span: span.at_start(), text: "int(".to_owned() },
            Edit { span: span.at_end(), text: ")".to_owned() },
        ];
        let shown = self.world.input.sources.text(span);
        Some(Fix::safe(format!("count a bool as a number: `int({shown})`"), edits))
    }

    pub(crate) fn divided(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        if let Some(made) = self.sent_one(left, "__divmod__", right, span)? {
            return Ok(made);
        }
        let (starts, [left, right]) = self.both_lent(left, right);
        if let Some(made) = self.sent_one(right, "__rdivmod__", left, span)? {
            return Ok(self.blocked(starts, made, span));
        }
        let whole = self.combined(Binary::FloorDiv, left, right, span)?;
        let rest = self.combined(Binary::Mod, left, right, span)?;
        let of = Type::Tuple([self.of(whole), self.of(rest)].into());
        let both = self.add(ExprKind::Make(vec![whole, rest]), of, span);
        Ok(self.blocked(starts, both, span))
    }

    pub(crate) fn widened(&mut self, id: ExprId, wanted: &Type) -> ExprId {
        let expr = &self.tree[id];
        let (span, is_int) = (expr.span, expr.of == Type::Int);
        if is_int && *wanted == Type::Float { self.add(ExprKind::Convert(id), Type::Float, span) } else { id }
    }

    pub(crate) fn library(&mut self, helper: Helper, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        self.library_called(helper.text(), args, span)
    }

    pub(crate) fn library_called(&mut self, name: &str, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let id = self.world.library_called(name, Vec::new())?;
        let result = self.result_of(id, span)?;
        Ok(self.add(ExprKind::Call(id, args), result, span))
    }

    pub(crate) fn compared(
        &mut self,
        op: Compare,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        if self.has_package(left, right) {
            return self.package_compared(op, (left, right), span);
        }
        match op {
            Compare::Is | Compare::IsNot => return self.same_object(op, left, right, span),
            Compare::In | Compare::NotIn => return self.holds(op, left, right, span),
            _ => {}
        }
        self.agree(&[left, right])?;
        let (left, right) = self.like_sides(op, left, right)?;
        if let Some(made) =
            self.either_number((left, right), span, |cx, left, right| cx.compared(op, left, right, span))
        {
            return made;
        }
        if let Some(made) = self.maybe_number(op, left, right, span) {
            return made;
        }
        let is_number = |one: ExprId| matches!(self.tree[one].of, Type::Int | Type::Float | Type::Bool);
        if is_number(left) && is_number(right) {
            return self.numbers_compared(op, left, right, span);
        }
        self.objects_compared(op, left, right, span)
    }

    fn has_member(&self, left: ExprId, right: ExprId) -> bool {
        [left, right]
            .iter()
            .any(|one| self.tree[*one].of.class().is_some_and(|class| self.world.members_of(class).is_some()))
    }

    fn is_named(&self, of: &Type) -> bool {
        let is_member = |one: &Type| one.class().is_some_and(|class| self.world.members_of(class).is_some());
        *of != Type::None && of.members().iter().all(|one| *one == Type::None || is_member(one))
    }

    fn same_object(&mut self, op: Compare, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        if let Some(made) = self.any_is_flag(left, right, span)? {
            return Ok(if op == Compare::Is { made } else { self.not(made, span) });
        }
        if let Some(made) = self.is_flag(left, right, span)? {
            return Ok(if op == Compare::Is { made } else { self.not(made, span) });
        }
        let (left, right) = (self.opened_any(left), self.opened_any(right));
        let (a, b) = (self.of(left), self.of(right));
        if self.has_member(left, right) || (self.is_named(&a) && self.is_named(&b)) {
            let op = if op == Compare::Is { Compare::Eq } else { Compare::NotEq };
            return self.objects_compared(op, left, right, span);
        }
        self.none_compared(op, left, right, span)
    }

    fn is_flag(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let of = self.of(left);
        let holds = of.members().iter().any(|one| *one.plain() == Type::Bool);
        if !holds || !matches!(self.tree[right].kind, ExprKind::Literal(Literal::Bool(_))) {
            return Ok(None);
        }
        if of.members().len() == 1 {
            return self.compared(Compare::Eq, left, right, span).map(Some);
        }
        let (kept, read) = self.lent(left);
        let is = self.is_member(read, vec![Type::Bool], span);
        let seen = self.seen_as(read, Type::Bool);
        let same = self.compared(Compare::Eq, seen, right, span)?;
        let both = self.add(ExprKind::And(is, same), Type::Bool, span);
        Ok(Some(self.add(ExprKind::Set(kept, left, both), Type::Bool, span)))
    }

    fn none_compared(&mut self, op: Compare, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let (a, b) = (self.of(left), self.of(right));
        let seen = if b == Type::None { left } else { right };
        if ![&a, &b].contains(&&Type::None) {
            return self.not_one_object(op, (left, &a), (right, &b), span);
        }
        let is = self.is_member(seen, vec![Type::None], span);
        Ok(if op == Compare::Is { is } else { self.not(is, span) })
    }

    fn not_one_object(
        &mut self,
        op: Compare,
        (left, a): (ExprId, &Type),
        (right, b): (ExprId, &Type),
        span: Span,
    ) -> Checked<ExprId> {
        let sign = if op == Compare::Is { "==" } else { "!=" };
        let (first, second) = (self.tree[left].span, self.tree[right].span);
        let between = Span { start: first.end, end: second.start, ..span };
        let is_value = |of: &Type| of.is_register() || *of == Type::Str;
        let fix = if a == b && is_value(a) && self.world.input.sources.text(between).trim().starts_with("is")
        {
            let (one, other) = (self.world.input.sources.text(first), self.world.input.sources.text(second));
            let told = format!(
                "compare the values: `{one} {sign} {other}`, which is also true of two equal values that Python keeps apart"
            );
            Fix::unsafe_one(told, vec![Edit { span: between, text: format!(" {sign} ") }])
        } else {
            Fix::help(
                "compare the values with `==`, or a field that tells two objects apart, like `a.id == b.id`",
            )
        };
        let text = "`is` compares with None, like `x is None`, or two members of one enum";
        self.fail_with(Code::UnsupportedOperator, span, text, fix)
    }

    fn like_sides(&mut self, op: Compare, left: ExprId, right: ExprId) -> Checked<(ExprId, ExprId)> {
        let (mut left, mut right) = (left, right);
        if self.world.is_any(&self.of(left)) != self.world.is_any(&self.of(right))
            && matches!(op, Compare::Eq | Compare::NotEq)
        {
            let any = self.world.any_type()?;
            left = self.fitted(left, &any).unwrap_or(left);
            right = self.fitted(right, &any).unwrap_or(right);
        }
        let is_alike = self.of(left) == self.of(right) && matches!(op, Compare::Eq | Compare::NotEq);
        if self.has_member(left, right) && !is_alike {
            (left, right) = (self.plain(left)?, self.plain(right)?);
        }
        let (a, b) = (self.of(left), self.of(right));
        if let (Type::Tuple(_), Some(_)) = (&a, self.world.many_of(&b)) {
            left = self.fitted(left, &b).unwrap_or(left);
        } else if let (Some(_), Type::Tuple(_)) = (self.world.many_of(&a), &b) {
            right = self.fitted(right, &a).unwrap_or(right);
        }
        Ok((left, right))
    }

    fn numbers_compared(&mut self, op: Compare, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let (left, right) = (self.counts(left), self.counts(right));
        match (self.tree[left].of == Type::Int, self.tree[right].of == Type::Int) {
            (true, false) if !self.is_exact(left) => {
                self.mixed(op, functions::INT_FLOAT, (left, right), span)
            }
            (false, true) if !self.is_exact(right) => {
                self.mixed(op, functions::FLOAT_INT, (left, right), span)
            }
            (one, other) => {
                let of = if one && other { Type::Int } else { Type::Float };
                let (left, right) = (self.widened(left, &of), self.widened(right, &of));
                Ok(self.add(ExprKind::Compare(op, left, right), Type::Bool, span))
            }
        }
    }

    pub(crate) fn counts(&mut self, id: ExprId) -> ExprId {
        let span = self.tree[id].span;
        if self.tree[id].of == Type::Bool { self.add(ExprKind::Convert(id), Type::Int, span) } else { id }
    }

    fn is_exact(&self, id: ExprId) -> bool {
        matches!(self.tree[id].kind, ExprKind::Literal(Literal::Int(n)) if n.unsigned_abs() <= 1 << 53)
    }

    fn mixed(&mut self, op: Compare, name: Helper, sides: (ExprId, ExprId), span: Span) -> Checked<ExprId> {
        let turned = matches!(op, Compare::More | Compare::MoreEq);
        let name = if turned { format!("{}_turned", name.text()) } else { name.text().to_owned() };
        let op = match op {
            Compare::More => Compare::Less,
            Compare::MoreEq => Compare::LessEq,
            other => other,
        };
        let order = self.library_called(&name, vec![sides.0, sides.1], span)?;
        let zero = self.literal(&Literal::Int(0), span)?;
        Ok(self.add(ExprKind::Compare(op, order, zero), Type::Bool, span))
    }
}
