use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Binary, Compare, Literal, Name, Unary};
use types::{ExprId, ExprKind, FuncId, StmtKind, Type};

use crate::context::FnCx;
use crate::funcs::{Derive, SHOWS};
use crate::{Checked, Failed};

fn special(op: Binary) -> &'static str {
    match op {
        Binary::Add => "add",
        Binary::Sub => "sub",
        Binary::Mul => "mul",
        Binary::MatMul => "matmul",
        Binary::Div => "truediv",
        Binary::FloorDiv => "floordiv",
        Binary::Mod => "mod",
        Binary::Pow => "pow",
        Binary::LeftShift => "lshift",
        Binary::RightShift => "rshift",
        Binary::BitAnd => "and",
        Binary::BitOr => "or",
        Binary::BitXor => "xor",
    }
}

fn order(op: Compare) -> (&'static str, &'static str) {
    match op {
        Compare::Less => ("__lt__", "__gt__"),
        Compare::LessEq => ("__le__", "__ge__"),
        Compare::More => ("__gt__", "__lt__"),
        _ => ("__ge__", "__le__"),
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn method_of(&mut self, of: ExprId, name: &str) -> Option<FuncId> {
        let class = self.tree[of].of.class()?;
        self.world.method(class, name)
    }

    pub(crate) fn sent_one(
        &mut self,
        own: ExprId,
        name: &str,
        other: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Some(func) = self.method_of(own, name) else {
            return Ok(None);
        };
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let Some(fitted) = params.get(1).and_then(|param| self.fitted(other, &param.kind)) else {
            return Ok(None);
        };
        self.send(func, own, vec![fitted], span).map(Some)
    }

    pub(crate) fn by_method(
        &mut self,
        op: Binary,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let name = special(op);
        if let Some(made) = self.sent_one(left, &format!("__{name}__"), right, span)? {
            return Ok(Some(made));
        }
        if self.tree[right].of.class().is_none() {
            return Ok(None);
        }
        let (kept, read) = self.lent(left);
        let made = self.sent_one(right, &format!("__r{name}__"), read, span)?;
        Ok(made.map(|made| {
            let of = self.of(made);
            self.add(ExprKind::Set(kept, left, made), of, span)
        }))
    }

    pub(crate) fn changed_in_place(
        &mut self,
        op: Binary,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let name = format!("__i{}__", special(op));
        match self.sent_one(left, &name, right, span)? {
            Some(made) if self.of(made) == Type::None => Ok(Some(made)),
            Some(_) => self.unsupported(&format!("a `{name}` that returns a value"), span),
            None => Ok(None),
        }
    }

    pub(crate) fn holds(&mut self, op: Compare, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let (a, b) = (self.of(left), self.of(right));
        let found = if (&a, &b) == (&Type::Str, &Type::Str) {
            Some(self.library("str_holds", vec![right, left], span)?)
        } else {
            self.sent_one(right, "__contains__", left, span)?
        };
        match found {
            Some(made) if op == Compare::NotIn => Ok(self.not(made, span)),
            Some(made) => Ok(made),
            None => self.fail(Code::UnsupportedOperator, span, format!("cannot look for {a} in {b}")),
        }
    }

    pub(crate) fn not(&mut self, made: ExprId, span: Span) -> ExprId {
        self.add(ExprKind::Unary(Unary::Not, made), Type::Bool, span)
    }

    pub(crate) fn objects_compared(
        &mut self,
        op: Compare,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        let (a, b) = (self.of(left), self.of(right));
        let sides = match (self.fitted(left, &b), self.fitted(right, &a)) {
            _ if a == b => (left, right),
            (_, Some(right)) => (left, right),
            (Some(left), _) => (left, right),
            _ => return self.incomparable(&a, &b, span),
        };
        let found = match op {
            Compare::Eq => self.equal(sides.0, sides.1, span)?,
            Compare::NotEq => self.unequal(sides.0, sides.1, span)?,
            _ => self.in_order(op, left, right, span)?,
        };
        match found {
            Some(made) => Ok(made),
            None => self.incomparable(&a, &b, span),
        }
    }

    fn unequal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        if let Some(made) = self.sent_one(left, "__ne__", right, span)? {
            return Ok(Some(made));
        }
        let same = self.equal(left, right, span)?;
        Ok(same.map(|same| self.not(same, span)))
    }

    fn in_order(&mut self, op: Compare, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let (a, b) = (self.of(left), self.of(right));
        if a == Type::Str && b == Type::Str {
            let order = self.library("text_order", vec![left, right], span)?;
            let zero = self.literal_int(0, span);
            return Ok(Some(self.add(ExprKind::Compare(op, order, zero), Type::Bool, span)));
        }
        let (name, turned) = order(op);
        if let Some(made) = self.sent_one(left, name, right, span)? {
            return Ok(Some(made));
        }
        if let Some(made) = self.sent_one(right, turned, left, span)? {
            return Ok(Some(made));
        }
        let has_order = matches!(a, Type::Tuple(_)) || self.data_of(&a).is_some_and(|(data, _)| data.orders);
        if !has_order {
            return Ok(None);
        }
        let (how, sides) = match op {
            Compare::Less => (Derive::Less, vec![left, right]),
            Compare::LessEq => (Derive::LessEq, vec![left, right]),
            Compare::More => (Derive::Less, vec![right, left]),
            _ => (Derive::LessEq, vec![right, left]),
        };
        let func = self.world.derived(how, &a);
        Ok(Some(self.add(ExprKind::Call(func, sides), Type::Bool, span)))
    }

    fn equal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let of = self.of(left);
        if of == Type::Str {
            return self.library("same_text", vec![left, right], span).map(Some);
        }
        if of.is_number() || of == Type::Bool {
            return Ok(Some(self.add(ExprKind::Compare(Compare::Eq, left, right), Type::Bool, span)));
        }
        if self.method_of(left, "__eq__").is_some() {
            return self.sent_one(left, "__eq__", right, span);
        }
        if !self.has_equal(&of) {
            return Ok(None);
        }
        let func = self.world.derived(Derive::Equal, &of);
        Ok(Some(self.add(ExprKind::Call(func, vec![left, right]), Type::Bool, span)))
    }

    fn has_equal(&self, of: &Type) -> bool {
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().all(|one| self.has_equal(one)),
            Type::Func(_) | Type::Raw(_) => false,
            _ => of.class().is_none_or(|class| {
                self.world.infos[large(class.0)].data.is_some_and(|data| data.equals)
                    || self.world.find_method(class, "__eq__").is_some()
            }),
        }
    }

    pub(crate) fn hash(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(value);
        if let Type::Int | Type::Float | Type::Bool | Type::Str = of {
            return self.library(&format!("hash_{of}"), vec![value], span);
        }
        if of == Type::None {
            return Ok(self.literal_int(7, span));
        }
        if let Some(func) = self.method_of(value, "__hash__") {
            return self.send(func, value, Vec::new(), span);
        }
        if of.class().is_some() || matches!(of, Type::Func(_) | Type::Raw(_)) {
            let text = format!("{of} cannot be a dict key or a set item");
            return self.fail(Code::InvalidKeyType, span, text);
        }
        let func = self.world.derived(Derive::Hash, &of);
        Ok(self.add(ExprKind::Call(func, vec![value]), Type::Int, span))
    }

    pub(crate) fn shown_text(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        match self.of(value) {
            Type::Str => return Ok(value),
            Type::Int => return self.library("int_text", vec![value], span),
            Type::Float => return self.library("float_text", vec![value], span),
            of @ Type::Union(_) => {
                let (_, maker, start) = self.maker(span)?;
                let func = self.world.derived(Derive::Text, &of);
                let shows = self.add(ExprKind::Call(func, vec![value, maker]), Type::None, span);
                return self.made_text(maker, vec![start, StmtKind::Expr(shows)], span);
            }
            _ => {}
        }
        if let Some(func) = self.method_of(value, "__str__") {
            return self.send(func, value, Vec::new(), span);
        }
        self.repr_text(value, span)
    }

    pub(crate) fn repr_text(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let (_, maker, start) = self.maker(span)?;
        let shows = self.shows(value, maker, span)?;
        self.made_text(maker, vec![start, StmtKind::Expr(shows)], span)
    }

    pub(crate) fn shows(&mut self, value: ExprId, maker: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(value);
        if matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
            return self.library(&format!("show_{of}"), vec![maker, value], span);
        }
        if let Some(func) = self.method_of(value, "__show__") {
            return self.send(func, value, vec![maker], span);
        }
        if let Some(func) = self.method_of(value, "__repr__") {
            let text = self.send(func, value, Vec::new(), span)?;
            return self.puts(maker, text, span);
        }
        let is_plain = of.class().is_some() && !self.data_of(&of).is_some_and(|(data, _)| data.shows);
        if is_plain || matches!(of, Type::Func(_) | Type::Raw(_)) {
            let text = format!("{of} has no `__repr__`, so it cannot be printed");
            return self.fail(Code::UnsupportedOperator, span, text);
        }
        if let Type::Class(class, _) = of
            && self.world.classes[class].is_open
        {
            let func = self.world.derived(Derive::Show, &self.world.own_type(class));
            self.world.reach(class, &Name::from(SHOWS));
            return Ok(self.add(ExprKind::Virtual(func, vec![value, maker]), Type::None, span));
        }
        let func = self.world.derived(Derive::Show, &of);
        Ok(self.add(ExprKind::Call(func, vec![value, maker]), Type::None, span))
    }

    pub(crate) fn puts(&mut self, maker: ExprId, text: ExprId, span: Span) -> Checked<ExprId> {
        let class = self.of(maker).class().ok_or(Failed)?;
        let add = self.world.method(class, "add").ok_or(Failed)?;
        self.send(add, maker, vec![text], span)
    }

    pub(crate) fn item(&mut self, of: ExprId, at: ast::ExprId, span: Span) -> Checked<ExprId> {
        let kind = self.of(of);
        if let ast::ExprKind::Slice(ends) = &self.exprs[at].kind {
            return self.sliced(of, ends, span);
        }
        let index = self.expr(at)?;
        if (&kind, self.of(index)) == (&Type::Str, Type::Int) {
            return self.library("str_item", vec![of, index], span);
        }
        match self.sent_one(of, "__getitem__", index, span)? {
            Some(made) => Ok(made),
            None if kind.members().contains(&Type::None) => self.may_be_none("read an item of it", of, span),
            None => {
                let text = format!("cannot read an item of {kind} by {}", self.of(index));
                self.fail(Code::UnsupportedOperator, span, text)
            }
        }
    }

    pub(crate) fn slice_ends(&mut self, ends: &[Option<ast::ExprId>], span: Span) -> Checked<Vec<ExprId>> {
        let wanted = Type::union([Type::Int, Type::None]);
        let mut out = Vec::new();
        for end in ends {
            let made = match end {
                Some(end) => self.expr(*end)?,
                None => self.literal(&Literal::None, span)?,
            };
            let Some(fitted) = self.fitted(made, &wanted) else {
                let text = format!("a slice takes int, got {}", self.of(made));
                return self.fail(Code::InvalidArgumentType, self.tree[made].span, text);
            };
            out.push(fitted);
        }
        Ok(out)
    }

    fn sliced(&mut self, of: ExprId, ends: &[Option<ast::ExprId>], span: Span) -> Checked<ExprId> {
        let ends = self.slice_ends(ends, span)?;
        if self.of(of) == Type::Str {
            let given = std::iter::once(of).chain(ends).collect();
            return self.library("str_slice", given, span);
        }
        match self.method_of(of, "__slice__") {
            Some(func) => self.send(func, of, ends, span),
            None => {
                let text = format!("cannot take a slice of {}", self.of(of));
                self.fail(Code::UnsupportedOperator, span, text)
            }
        }
    }

    pub(crate) fn numbers(&mut self, name: &str, args: &[ast::ExprId]) -> Checked<Vec<ExprId>> {
        let mut out = Vec::new();
        for (at, id) in args.iter().enumerate() {
            let made = self.expr(*id)?;
            let got = self.of(made);
            if got != Type::Int {
                let text = format!("argument {} of `{name}` must be int, got {got}", at + 1);
                return self.fail(Code::InvalidArgumentType, self.exprs[*id].span, text);
            }
            out.push(made);
        }
        Ok(out)
    }

    pub(crate) fn text_literal(&mut self, text: &str, span: Span) -> ExprId {
        self.add(ExprKind::Literal(Literal::Str(text.into())), Type::Str, span)
    }
}
