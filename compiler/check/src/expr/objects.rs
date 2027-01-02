use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Binary, Compare, Literal, Unary};
use types::{ExprId, ExprKind, FuncId, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::{Derive, SHOWS};
use declare::name::names::{classes, functions};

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

pub(crate) fn order(op: Compare) -> (&'static str, &'static str) {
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
        let func = self.handed(func, Some(own), &[other])?;
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let Some(fitted) = params.get(1).and_then(|param| self.passed_as(other, param)) else {
            return Ok(None);
        };
        self.send(func, own, vec![fitted], span).map(Some)
    }

    pub(super) fn by_method(
        &mut self,
        op: Binary,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if op == Binary::Add
            && let Some(made) = self.tuples_joined(left, right, span)
        {
            return Ok(Some(made));
        }
        if op == Binary::Add
            && let Some(made) = self.new_added(left, right, span)?
        {
            return Ok(Some(made));
        }
        let name = special(op);
        let asked = self.for_float(left, format!("__{name}__"), right);
        if let Some(made) = self.sent_one(left, &asked, right, span)? {
            return Ok(Some(made));
        }
        if self.tree[right].of.class().is_none() {
            return Ok(None);
        }
        let (kept, read) = self.lent(left);
        let asked = self.for_float(right, format!("__r{name}__"), left);
        let made = self.sent_one(right, &asked, read, span)?;
        Ok(made.map(|made| {
            let of = self.of(made);
            self.add(ExprKind::Set(kept, left, made), of, span)
        }))
    }

    fn for_float(&mut self, own: ExprId, name: String, other: ExprId) -> String {
        let twin = format!("{}__float", name.trim_matches('_'));
        let has_twin = self.of(other) == Type::Float && self.method_of(own, &twin).is_some();
        if has_twin { twin } else { name }
    }

    fn new_added(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let of = self.of(left);
        let is_list = self.world.args_as(&of, classes::LIST).is_some();
        let is_moved = is_list && of == self.of(right) && self.is_new(left) && self.is_new(right);
        if !is_moved || self.world.is_shared_item(&of) {
            return Ok(None);
        }
        let (local, read) = self.kept(left);
        let more = self.changed_in_place(Binary::Add, read, right, span)?.ok_or(Failed)?;
        Ok(Some(self.blocked(vec![StmtKind::Set(local, left), StmtKind::Expr(more)], read, span)))
    }

    pub(crate) fn changed_in_place(
        &mut self,
        op: Binary,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let name = format!("__i{}__", special(op));
        let right =
            if matches!(op, Binary::Sub | Binary::BitAnd) { self.seen_like(right, left) } else { right };
        match self.sent_one(left, &name, right, span)? {
            Some(made) if self.of(made) == Type::None => Ok(Some(made)),
            Some(made) => self.other_result(&name, made, span).map(Some),
            None => Ok(None),
        }
    }

    pub(crate) fn holds(&mut self, op: Compare, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let right = if self.world.stands_for(&self.of(right)) == Some(Type::Str) {
            self.plain(right)?
        } else {
            right
        };
        let of = self.of(right);
        let sides = self.world.sides_of(&of);
        let is_tuple = sides.is_some();
        let taken = match sides {
            Some(all) => all,
            _ => self.class_args(right).map_or_else(|_| vec![of.clone()], |(_, args)| args),
        };
        self.seek(left, &taken);
        let is_ordered =
            !is_tuple && (self.is_still(right) || matches!(self.tree[left].kind, ExprKind::Literal(_)));
        let found = if is_ordered {
            self.found_in(left, right, &taken, span)?
        } else {
            let (starts, [item, home]) = self.both_lent(left, right);
            let found = self.found_in(item, home, &taken, span)?;
            found.map(|found| self.blocked(starts, found, span))
        };
        let made = match found {
            Some(made) => made,
            None => self.found_equal((left, right), &taken, span)?,
        };
        Ok(if op == Compare::NotIn { self.not(made, span) } else { made })
    }

    fn is_still(&self, id: ExprId) -> bool {
        match &self.tree[id].kind {
            ExprKind::Literal(_) => true,
            ExprKind::Make(parts) => parts.iter().all(|part| self.is_still(*part)),
            _ => self.spot(id).is_some(),
        }
    }

    fn found_in(
        &mut self,
        left: ExprId,
        right: ExprId,
        taken: &[Type],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if self.world.sides_of(&self.of(right)).is_some() {
            return self.among(left, right, span).map(Some);
        }
        if (self.of(left), self.of(right)) == (Type::Str, Type::Str) {
            return self.library(functions::STR_HOLDS, vec![right, left], span).map(Some);
        }
        self.held_in(left, right, taken, span)
    }

    pub(crate) fn not(&mut self, made: ExprId, span: Span) -> ExprId {
        self.add(ExprKind::Unary(Unary::Not, made), Type::Bool, span)
    }

    pub(super) fn objects_compared(
        &mut self,
        op: Compare,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        let (mut left, mut right) = (left, right);
        if self.of(left) != self.of(right) {
            (left, right) = (self.as_tuple(left), self.as_tuple(right));
            (left, right) = (self.thawed(left)?, self.thawed(right)?);
            (left, right) = (self.as_bytes(left, right)?, self.as_bytes(right, left)?);
        }
        if let Some((op, left, right)) = self.evened(op, left, right, span) {
            return self.objects_compared(op, left, right, span);
        }
        if let Some(made) = self.alike(op, left, right, span)? {
            return Ok(made);
        }
        if let Some(made) = self.compared_by_either(op, left, right, span)? {
            return Ok(made);
        }
        let Some(sides) = self.sides_alike(op, left, right) else {
            return self.incomparable(op, (left, right), span);
        };
        let found = match op {
            Compare::Eq => self.equal(sides.0, sides.1, span)?,
            Compare::NotEq => self.unequal(sides.0, sides.1, span)?,
            _ => self.in_order(op, left, right, span)?,
        };
        match found {
            Some(made) => Ok(made),
            None => self.incomparable(op, (left, right), span),
        }
    }

    fn compared_by_either(
        &mut self,
        op: Compare,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if self.of(left) == self.of(right) {
            return Ok(None);
        }
        let (name, turned) =
            if matches!(op, Compare::Eq | Compare::NotEq) { ("__eq__", "__eq__") } else { order(op) };
        let made = match self.sent_wide(left, name, right, span)? {
            Some(made) => Some(made),
            None => self.sent_wide(right, turned, left, span)?,
        };
        Ok(made.map(|made| if op == Compare::NotEq { self.not(made, span) } else { made }))
    }

    fn sent_wide(&mut self, own: ExprId, name: &str, other: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let Some(func) = self.method_of(own, name) else { return Ok(None) };
        let of = self.of(other);
        if self.takes_wide(func, &of) { self.sent_one(own, name, other, span) } else { Ok(None) }
    }

    fn sides_alike(&mut self, op: Compare, left: ExprId, right: ExprId) -> Option<(ExprId, ExprId)> {
        let (a, b) = (self.of(left), self.of(right));
        if a == b {
            return Some((left, right));
        }
        match (self.fitted(left, &b), self.fitted(right, &a)) {
            (_, Some(right)) => Some((left, right)),
            (Some(left), _) => Some((left, right)),
            _ => self.both_wider(op, left, right),
        }
    }

    fn both_wider(&mut self, op: Compare, left: ExprId, right: ExprId) -> Option<(ExprId, ExprId)> {
        let (a, b) = (self.of(left), self.of(right));
        let shares = a.members().iter().any(|one| b.members().contains(one));
        if !shares || !matches!(op, Compare::Eq | Compare::NotEq) {
            return None;
        }
        let both = Type::union([a, b]);
        Some((self.fitted(left, &both)?, self.fitted(right, &both)?))
    }

    fn in_order(&mut self, op: Compare, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let (a, b) = (self.of(left), self.of(right));
        if a == Type::Str && b == Type::Str {
            let order = self.library(functions::TEXT_ORDER, vec![left, right], span)?;
            let zero = self.literal_int(0, span);
            return Ok(Some(self.add(ExprKind::Compare(op, order, zero), Type::Bool, span)));
        }
        let (name, turned) = order(op);
        if let Some(made) = self.sent_one(left, name, right, span)? {
            return Ok(Some(made));
        }
        let has_order = matches!(a, Type::Tuple(_)) || self.world.order_home(&a).is_some();
        if !has_order {
            return self.sent_one(right, turned, left, span);
        }
        if self.may_be_below(left) || self.may_be_below(right) {
            return self.unsupported(&format!("an order of {a}, whose objects may be of a subclass,"), span);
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

    pub(crate) fn hash(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let value = self.plain(value)?;
        let of = self.of(value);
        if let Type::Int | Type::Float | Type::Bool | Type::Str = of {
            return self.library_called(&format!("hash_{of}"), vec![value], span);
        }
        if of == Type::None {
            return Ok(self.literal_int(7, span));
        }
        if let Some(func) = self.method_of(value, "__hash__") {
            let made = self.send(func, value, Vec::new(), span)?;
            return self.library(functions::HASH_GIVEN, vec![made], span);
        }
        if self.world.record_fields(&of).is_some() {
            let made = self.as_tuple(value);
            return self.hash(made, span);
        }
        let is_frozen = self.is_frozen_key(&of);
        if !is_frozen && of.class().is_some() || matches!(of, Type::Func(_) | Type::Raw(_)) {
            let text = format!("{of} cannot be a dict key or a set item");
            return self.fail(Code::InvalidKeyType, span, text);
        }
        let func = self.world.derived(Derive::Hash, &of);
        Ok(self.add(ExprKind::Call(func, vec![value]), Type::Int, span))
    }

    pub(crate) fn is_frozen_key(&self, of: &Type) -> bool {
        let is_open = of.class().is_none_or(|class| self.world.classes[class].is_open);
        !is_open && self.data_of(of).is_some_and(|(data, _)| data.is_frozen && data.equals)
    }

    pub(crate) fn shown_text(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        self.can_show(value, span, true)?;
        match self.of(value) {
            Type::Str => return Ok(value),
            Type::Int => return self.library(functions::INT_TEXT, vec![value], span),
            Type::Float => return self.library(functions::FLOAT_TEXT, vec![value], span),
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
        self.can_show(value, span, false)?;
        if let Some(text) = self.args_shown(value, span)? {
            return self.puts(maker, text, span);
        }
        let of = self.of(value);
        if matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
            return self.library_called(&format!("show_{of}"), vec![maker, value], span);
        }
        if let Some(func) = self.method_of(value, "__show__") {
            return self.send(func, value, vec![maker], span);
        }
        if let Some(func) = self.method_of(value, "__repr__") {
            let text = self.send(func, value, Vec::new(), span)?;
            return self.puts(maker, text, span);
        }
        let is_plain = of.class().is_some_and(|class| {
            !self.world.classes[class].is_protocol && !self.data_of(&of).is_some_and(|(data, _)| data.shows)
        });
        if is_plain || matches!(of, Type::Func(_) | Type::Raw(_)) {
            let text = format!("{of} has no `__repr__`, so it cannot be printed");
            return self.fail(Code::UnsupportedOperator, span, text);
        }
        if let Type::Class(class, _) = of
            && self.world.classes[class].is_open
        {
            let func = self.world.derived(Derive::Show, &self.world.own_type(class));
            self.world.reach(class, SHOWS, Vec::new(), None);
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
        if self.is_package(&self.of(of)) {
            let key = self.package_key(at)?;
            return self.item_at(of, key, span);
        }
        if let ast::ExprKind::Slice(ends) = &self.exprs[at].kind {
            return self.sliced(of, ends, span);
        }
        self.told_by_read(of, at)?;
        let index = self.expr(at)?;
        self.item_at(of, index, span)
    }

    pub(crate) fn told_by_read(&mut self, of: ExprId, at: ast::ExprId) -> Checked<()> {
        let reads = self.is_open_type(&self.of(of)) && self.method_of(of, "__getitem__").is_some();
        if reads && self.learn_by_method(of, "__getitem__", &[at]) { Err(Failed) } else { Ok(()) }
    }

    pub(crate) fn item_at(&mut self, of: ExprId, index: ExprId, span: Span) -> Checked<ExprId> {
        let kind = self.of(of);
        if (&kind, self.of(index)) == (&Type::Str, Type::Int) {
            return self.library(functions::STR_ITEM, vec![of, index], span);
        }
        match self.sent_one(of, "__getitem__", index, span)? {
            Some(made) => Ok(made),
            None if kind.members().contains(&Type::None) => self.may_be_none("read an item of it", of, span),
            None => self.no_item_read(&kind, index, span),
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
                return self.fail(Code::InvalidIndex, self.tree[made].span, text);
            };
            out.push(fitted);
        }
        Ok(out)
    }

    fn sliced(&mut self, of: ExprId, ends: &[Option<ast::ExprId>], span: Span) -> Checked<ExprId> {
        let ends = self.slice_ends(ends, span)?;
        if self.of(of) == Type::Str {
            let given = std::iter::once(of).chain(ends).collect();
            return self.library(functions::STR_SLICE, given, span);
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
