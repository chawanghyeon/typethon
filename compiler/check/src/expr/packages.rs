use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Many, Unary};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::call::objects::Sends;
use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::name::names::{Helper, classes, functions, methods};

const LIST: i64 = 5;
const TUPLE: i64 = 6;
const SET: i64 = 8;

fn of_scalar(of: &Type) -> Option<(Helper, Helper, i64)> {
    Some(match of {
        Type::None => (functions::PACKAGE_OF_NONE, functions::NONE_OF_PACKAGE, 0),
        Type::Int => (functions::PACKAGE_OF_INT, functions::INT_OF_PACKAGE, 1),
        Type::Float => (functions::PACKAGE_OF_FLOAT, functions::FLOAT_OF_PACKAGE, 2),
        Type::Bool => (functions::PACKAGE_OF_BOOL, functions::BOOL_OF_PACKAGE, 3),
        Type::Str => (functions::PACKAGE_OF_STR, functions::STR_OF_PACKAGE, 4),
        _ => return None,
    })
}

const ANYTHING: (Helper, Helper, i64) = (functions::PACKAGE_OF_ANY, functions::ANY_OF_PACKAGE, 14);

const OCTETS: (Helper, Helper, i64) = (functions::PACKAGE_OF_BYTES, functions::BYTES_OF_PACKAGE, 10);

const HOLDERS: [(&str, Helper, Helper, i64); 5] = [
    (classes::LIST, functions::PACKAGE_OF_LIST, functions::LIST_OF_PACKAGE, LIST),
    (classes::TUPLE, functions::PACKAGE_OF_MANY, functions::MANY_OF_PACKAGE, TUPLE),
    (classes::DICT, functions::PACKAGE_OF_DICT, functions::DICT_OF_PACKAGE, 7),
    (classes::SET, functions::PACKAGE_OF_SET, functions::SET_OF_PACKAGE, SET),
    (classes::FROZENSET, functions::PACKAGE_OF_FROZENSET, functions::FROZENSET_OF_PACKAGE, 9),
];

fn number_of(op: Binary) -> i64 {
    match op {
        Binary::Add => 0,
        Binary::Sub => 1,
        Binary::Mul => 2,
        Binary::MatMul => 3,
        Binary::Div => 4,
        Binary::FloorDiv => 5,
        Binary::Mod => 6,
        Binary::LeftShift => 7,
        Binary::RightShift => 8,
        Binary::BitAnd => 9,
        Binary::BitOr => 10,
        Binary::BitXor => 11,
        Binary::Pow => 12,
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn is_package(&self, of: &Type) -> bool {
        self.scope.in_program() && self.is_object(of)
    }

    fn plain_border(&self, of: &Type) -> Option<(Helper, Helper, i64)> {
        if self.world.args_as(of, classes::BYTES).is_some() {
            return Some(OCTETS);
        }
        if self.world.is_any(of) { Some(ANYTHING) } else { of_scalar(of) }
    }

    fn is_object(&self, of: &Type) -> bool {
        self.world.args_as(of, classes::PACKAGE).is_some()
    }

    pub(super) fn has_package(&self, one: ExprId, other: ExprId) -> bool {
        self.is_package(&self.of(one)) || self.is_package(&self.of(other))
    }

    pub(super) fn package_loaded(&mut self, package: &ast::Package, span: Span) -> Checked<ExprId> {
        let mut args = vec![self.text_literal(&package.load, span), self.text_literal(&package.module, span)];
        let Some(part) = &package.part else {
            return self.library(functions::PACKAGE_IMPORT, args, span);
        };
        args.push(self.text_literal(part, span));
        self.library(functions::PACKAGE_PART, args, span)
    }

    pub(crate) fn package_from(&mut self, made: ExprId) -> Option<ExprId> {
        let (of, span) = (self.of(made), self.tree[made].span);
        if self.is_package(&of) {
            return Some(made);
        }
        if !self.goes_out(&of) {
            return None;
        }
        if self.scope.in_program() && self.object_type(&of).is_some() && of.lent().is_none() {
            return self.object_given(made, Sends::Whole);
        }
        if self.scope.in_program() && !self.world.classes.is_shared(&of) {
            return self.made_by(functions::PACKAGE_TAKEN, vec![of], vec![made], span);
        }
        self.package_shown(made)
    }

    pub(crate) fn goes_out(&self, of: &Type) -> bool {
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().all(|one| self.goes_out(one)),
            Type::Lent(inner) | Type::To(inner) => self.goes_out(inner),
            _ if self.plain_border(of).is_some() || self.is_object(of) => true,
            _ if self.world.crosses_as_class(of).is_some() || self.error_goes(of) => true,
            _ if self.world.twin(of).is_some() => true,
            _ if let Some(func) = self.world.func_type(of) => self.function_goes(&func),
            _ => HOLDERS
                .iter()
                .find_map(|(name, ..)| self.world.args_as(of, name))
                .is_some_and(|args| args.iter().all(|one| self.goes_out(one))),
        }
    }

    pub(crate) fn package_shown(&mut self, made: ExprId) -> Option<ExprId> {
        let (of, span) = (self.of(made), self.tree[made].span);
        if self.is_object(&of) {
            return Some(made);
        }
        if let Some((maker, ..)) = self.plain_border(&of) {
            let none = Vec::new();
            let args = if of == Type::None { none } else { vec![made] };
            return self.library(maker, args, span).ok();
        }
        match &of {
            Type::Lent(inner) | Type::To(inner) => {
                let seen = self.add(ExprKind::Member(made), (**inner).clone(), span);
                self.package_shown(seen)
            }
            Type::Union(_) => self.by_member(made, span, |cx, one| cx.package_shown(one).ok_or(Failed)).ok(),
            Type::Tuple(all) => self.package_of_tuple(made, all, span),
            _ => self.named_shown(made, span),
        }
    }

    fn named_shown(&mut self, made: ExprId, span: Span) -> Option<ExprId> {
        let of = self.of(made);
        if self.error_goes(&of) || self.world.crosses_as_class(&of).is_some() {
            return self.class_sent(made);
        }
        if let Some(class) = self.world.twin(&of) {
            let func = self.world.method(class, methods::SENT_OUT)?;
            return self.send(func, made, Vec::new(), span).ok();
        }
        if self.world.func_type(&of).is_some() {
            return self.callable_given(made).ok().flatten();
        }
        let (name, maker, ..) = HOLDERS.iter().find(|(name, ..)| self.world.args_as(&of, name).is_some())?;
        let args = self.world.args_as(&of, name)?.to_vec();
        self.made_by(*maker, args, vec![made], span)
    }

    fn class_sent(&mut self, made: ExprId) -> Option<ExprId> {
        self.error_shown(made)
            .or_else(|| self.value_shown(made))
            .or_else(|| self.object_given(made, Sends::Part(false)))
    }

    fn package_of_tuple(&mut self, made: ExprId, all: &[Type], span: Span) -> Option<ExprId> {
        let (local, read) = self.lent(made);
        let start = self.starts(local, made);
        let mut steps = Vec::new();
        for part in self.fields_of(read, all, span) {
            steps.push(Step::of(self.package_shown(part)?));
        }
        let list = self.packages_listed(steps, span).ok()?;
        let kind = self.literal_int(TUPLE, span);
        let whole = self.library(functions::PACKAGE_OF_PARTS, vec![kind, list], span).ok()?;
        Some(self.blocked(vec![start], whole, span))
    }

    pub(crate) fn package_tuple(&mut self, parts: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let list = self.packages_listed(parts.into_iter().map(Step::of).collect(), span)?;
        let kind = self.literal_int(TUPLE, span);
        self.library(functions::PACKAGE_OF_PARTS, vec![kind, list], span)
    }

    pub(crate) fn package_type(&mut self) -> Checked<Type> {
        let decl = self.world.library_class(classes::PACKAGE).ok_or(Failed)?;
        Ok(self.world.class_type(decl, Vec::new()))
    }

    pub(crate) fn packages_listed(&mut self, steps: Vec<Step>, span: Span) -> Checked<ExprId> {
        let of = self.package_type()?;
        self.filled(Many::List, steps, vec![of], span)
    }

    pub(crate) fn raw_typed(&mut self, made: &[ExprId]) -> Checked<ExprId> {
        let [value, holder] = made[..] else {
            return Err(Failed);
        };
        let item = self.item_kept_in(holder)?;
        self.typed_from(value, &item).ok_or(Failed)
    }

    pub(crate) fn typed_from(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        if !self.goes_out(wanted) {
            return None;
        }
        let span = self.tree[made].span;
        if self.spot(made).is_some() {
            return self.typed_read(made, wanted, &wanted.to_string());
        }
        let (local, read) = self.lent(made);
        let start = self.starts(local, made);
        let value = self.typed_read(read, wanted, &wanted.to_string())?;
        Some(self.blocked(vec![start], value, span))
    }

    fn typed_read(&mut self, made: ExprId, wanted: &Type, title: &str) -> Option<ExprId> {
        let span = self.tree[made].span;
        if self.is_object(wanted) {
            return Some(made);
        }
        let shown = self.text_literal(title, span);
        if let Some((_, reader, _)) = self.plain_border(wanted) {
            return self.library(reader, vec![made, shown], span).ok();
        }
        if self.object_type(wanted).is_some() {
            return self.object_read(made, wanted);
        }
        if self.world.func_type(wanted).is_some() {
            return self.callable_read((made, shown), wanted).ok();
        }
        if self.error_goes(wanted) {
            return self.error_read((made, shown), wanted);
        }
        if self.world.crosses_as_value(wanted).is_some() {
            return self.value_read(made, wanted);
        }
        if let Some(class) = self.world.twin(wanted) {
            return self.asked_twin((class, methods::READ_IN), vec![made, shown]);
        }
        match wanted {
            Type::Tuple(all) => self.parts_typed(made, all, title),
            Type::Union(all) => self.member_typed(made, (wanted, all), title),
            _ => {
                let known = HOLDERS.iter().find(|(name, ..)| self.world.args_as(wanted, name).is_some())?;
                let args = self.world.args_as(wanted, known.0)?.to_vec();
                self.made_by(known.2, args, vec![made, shown], span)
            }
        }
    }

    fn parts_typed(&mut self, made: ExprId, all: &[Type], title: &str) -> Option<ExprId> {
        let span = self.tree[made].span;
        let count = self.literal_int(i64::try_from(all.len()).ok()?, span);
        let title = self.text_literal(title, span);
        let list = self.library(functions::PACKAGE_PARTS, vec![made, count, title], span).ok()?;
        self.parts_made(list, (all, Type::Tuple(all.into())), |cx, part, (_, one)| cx.typed_from(part, one))
    }

    fn member_typed(&mut self, made: ExprId, (whole, all): (&Type, &[Type]), title: &str) -> Option<ExprId> {
        let span = self.tree[made].span;
        let mut order: Vec<&Type> = all.iter().collect();
        let is_class = |one: &Type| {
            self.world.crosses_as_class(one).is_some()
                || self.world.func_type(one).is_some()
                || self.world.twin(one).is_some()
        };
        order.sort_by_key(|one| (self.is_object(one), **one == Type::Float, !is_class(one)));
        let (last, tested) = order.split_last()?;
        let read = self.typed_read(made, last, title)?;
        let mut out = self.add(ExprKind::Into(read), whole.clone(), span);
        for one in tested {
            if let Some(is) = self.is_apart(made, one) {
                let read = self.typed_read(made, one, title)?;
                out = self.picked_member(is, read, out);
                continue;
            }
            let holder = HOLDERS.iter().find(|(name, ..)| self.world.args_as(one, name).is_some());
            let kind = match one {
                Type::Tuple(_) => TUPLE,
                _ => self.plain_border(one).map(|known| known.2).or(holder.map(|known| known.3))?,
            };
            let kind = self.literal_int(kind, span);
            let is = self.library(functions::PACKAGE_IS_KIND, vec![made, kind], span).ok()?;
            let read = self.typed_read(made, one, title)?;
            out = self.picked_member(is, read, out);
        }
        Some(out)
    }

    fn asked_twin(&mut self, (class, name): (ClassId, &str), args: Vec<ExprId>) -> Option<ExprId> {
        let (func, span) = (self.world.method(class, name)?, self.tree[*args.first()?].span);
        let gives = self.result_of(func, span).ok()?;
        Some(self.add(ExprKind::Call(func, args), gives, span))
    }

    fn is_apart(&mut self, made: ExprId, one: &Type) -> Option<ExprId> {
        if let Some(class) = self.world.twin(one) {
            return self.asked_twin((class, methods::IS_OUTSIDE), vec![made]);
        }
        if self.world.func_type(one).is_none() {
            return self.object_is(made, one);
        }
        self.library(functions::PACKAGE_CALLS, vec![made], self.tree[made].span).ok()
    }

    pub(crate) fn sent_outside(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        if self.is_package(wanted) {
            self.package_from(made)
        } else if self.is_package(&self.of(made)) {
            self.typed_from(made, wanted)
        } else {
            self.any_from(made)
        }
    }

    pub(crate) fn read_from_outside(&mut self, made: ExprId, got: &Type, wanted: &Type) -> Option<ExprId> {
        if self.is_package(got) { self.typed_from(made, wanted) } else { self.read_as(made, wanted) }
    }

    pub(crate) fn package_attribute(&mut self, made: ExprId, name: &str, span: Span) -> Checked<ExprId> {
        let name = self.text_literal(name, span);
        self.library(functions::PACKAGE_READ, vec![made, name], span)
    }

    pub(crate) fn as_package(&mut self, made: ExprId) -> Checked<ExprId> {
        if let Some(made) = self.package_from(made) {
            return Ok(made);
        }
        if self.world.func_type(&self.of(made)).is_some()
            && let Some(made) = self.callable_given(made)?
        {
            return Ok(made);
        }
        let (of, span) = (self.of(made), self.tree[made].span);
        let text = format!("a Python package cannot be given {of}");
        let help = Fix::help(
            "give it numbers, texts, bytes, None, or a list, tuple, dict or set of them, or an object that a package made",
        );
        self.fail_with(Code::InvalidArgumentType, span, text, help)
    }

    pub(crate) fn package_given(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        if let Some(class) = self.python_class(id)? {
            return Ok(class);
        }
        if let Some(function) = self.function_given(id)? {
            return Ok(function);
        }
        if let Some(shown) = self.display_given(id)? {
            return Ok(shown);
        }
        let made = self.expr(id)?;
        let made = self.has_value(id, made)?;
        self.as_package(made)
    }

    fn display_given(&mut self, id: ast::ExprId) -> Checked<Option<ExprId>> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        let is_plain = |all: &[ast::ExprId]| !all.iter().any(|one| matches!(exprs[*one].kind, Ast::Star(_)));
        let (kind, all) = match &exprs[id].kind {
            Ast::List(all) => (LIST, all),
            Ast::Tuple(all) => (TUPLE, all),
            Ast::Set(all) => (SET, all),
            Ast::Dict(rows) => return self.rows_given(rows, span),
            _ => return Ok(None),
        };
        if !is_plain(all) {
            return Ok(None);
        }
        let list = self.all_given(all.iter().copied(), span)?;
        let kind = self.literal_int(kind, span);
        self.library(functions::PACKAGE_OF_PARTS, vec![kind, list], span).map(Some)
    }

    fn all_given(&mut self, all: impl Iterator<Item = ast::ExprId>, span: Span) -> Checked<ExprId> {
        let mut steps = Vec::new();
        for one in all {
            steps.push(Step::of(self.package_given(one)?));
        }
        self.packages_listed(steps, span)
    }

    fn rows_given(
        &mut self,
        rows: &[(Option<ast::ExprId>, ast::ExprId)],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if rows.iter().any(|(key, _)| key.is_none()) {
            return Ok(None);
        }
        let list =
            self.all_given(rows.iter().flat_map(|(key, item)| key.iter().copied().chain([*item])), span)?;
        self.library(functions::PACKAGE_OF_ROWS, vec![list], span).map(Some)
    }

    pub(crate) fn package_called(&mut self, own: ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let is_star = |id: &ast::ExprId| matches!(self.exprs[*id].kind, Ast::Star(_));
        let is_plain = !call.args.iter().any(is_star) && call.keywords.iter().all(|one| one.name.is_some());
        let (mut steps, mut names) = (Vec::new(), String::new());
        for id in &call.args {
            let (id, mark) = match self.exprs[*id].kind {
                Ast::Star(inner) => (inner, "*"),
                _ => (*id, ""),
            };
            steps.push(Step::of(self.package_given(id)?));
            if !is_plain {
                names.push_str(mark);
                names.push('\0');
            }
        }
        for keyword in &call.keywords {
            steps.push(Step::of(self.package_given(keyword.value)?));
            names.push_str(keyword.name.as_deref().unwrap_or("**"));
            names.push('\0');
        }
        let list = self.packages_listed(steps, span)?;
        let names = self.text_literal(&names, span);
        let helper = if is_plain { functions::PACKAGE_CALL } else { functions::PACKAGE_CALL_SPREAD };
        self.library(helper, vec![own, list, names], span)
    }

    pub(crate) fn package_combined(
        &mut self,
        (op, changes): (Binary, bool),
        (left, right): (ExprId, ExprId),
        span: Span,
    ) -> Checked<ExprId> {
        let (left, right) = (self.as_package(left)?, self.as_package(right)?);
        let op = self.literal_int(number_of(op), span);
        let changes = self.literal(&ast::Literal::Bool(changes), span)?;
        self.library(functions::PACKAGE_TWO, vec![op, changes, left, right], span)
    }

    pub(super) fn package_unary(&mut self, op: Unary, made: ExprId, span: Span) -> Checked<ExprId> {
        let number = match op {
            Unary::Neg => 0,
            Unary::Pos => 1,
            _ => 2,
        };
        let op = self.literal_int(number, span);
        self.library(functions::PACKAGE_ONE, vec![op, made], span)
    }

    pub(super) fn package_compared(
        &mut self,
        op: Compare,
        (left, right): (ExprId, ExprId),
        span: Span,
    ) -> Checked<ExprId> {
        let (left, right) = (self.as_package(left)?, self.as_package(right)?);
        let number = match op {
            Compare::Less => 0,
            Compare::LessEq => 1,
            Compare::Eq => 2,
            Compare::NotEq => 3,
            Compare::More => 4,
            Compare::MoreEq => 5,
            Compare::Is | Compare::IsNot => {
                let is = self.library(functions::PACKAGE_IS, vec![left, right], span)?;
                return Ok(if op == Compare::Is { is } else { self.not(is, span) });
            }
            Compare::In | Compare::NotIn => {
                let holds = self.library(functions::PACKAGE_HOLDS, vec![left, right], span)?;
                return Ok(if op == Compare::In { holds } else { self.not(holds, span) });
            }
        };
        let op = self.literal_int(number, span);
        self.library(functions::PACKAGE_COMPARE, vec![op, left, right], span)
    }

    pub(crate) fn package_key(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let span = self.exprs[id].span;
        match &self.exprs[id].kind {
            Ast::Slice(ends) => self.package_slice(ends, span),
            Ast::Tuple(all) => {
                let mut parts = Vec::new();
                for one in all {
                    parts.push(self.package_key(*one)?);
                }
                self.package_tuple(parts, span)
            }
            _ => self.package_given(id),
        }
    }

    fn package_slice(&mut self, ends: &[Option<ast::ExprId>], span: Span) -> Checked<ExprId> {
        let mut made = Vec::new();
        for end in ends {
            made.push(match end {
                Some(end) => self.package_given(*end)?,
                None => self.library(functions::PACKAGE_OF_NONE, Vec::new(), span)?,
            });
        }
        while made.len() < 3 {
            made.push(self.library(functions::PACKAGE_OF_NONE, Vec::new(), span)?);
        }
        self.library(functions::PACKAGE_SLICE, made, span)
    }
}
