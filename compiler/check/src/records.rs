use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{self as ast, Compare, Literal, Many, Name};
use types::{ClassId, ExprId, ExprKind, Field, StmtKind, Type};

use crate::context::FnCx;
use crate::data::Shape;
use crate::displays::Step;
use crate::stores::Given;
use crate::world::World;
use crate::{Checked, Failed};

type Ends = [Option<i64>; 3];

fn picked_places([start, stop, step]: Ends, long: i64) -> Option<Vec<usize>> {
    let step = step.unwrap_or(1);
    let (low, high) = if step > 0 { (0, long) } else { (-1, long - 1) };
    let bound = |end: i64| (if end < 0 { end.saturating_add(long) } else { end }).clamp(low, high);
    let (first, last) = if step > 0 { (low, high) } else { (high, low) };
    let (mut at, stop) = (start.map_or(first, bound), stop.map_or(last, bound));
    let mut found = Vec::new();
    while step != 0 && (if step > 0 { at < stop } else { at > stop }) {
        found.push(usize::try_from(at).ok()?);
        at = at.saturating_add(step);
    }
    (step != 0).then_some(found)
}

impl World<'_> {
    pub(crate) fn record_fields(&self, of: &Type) -> Option<&[Field]> {
        let class = of.class()?;
        let data = self.infos[large(class.0)].data.filter(|data| data.is_record);
        data.map(|_| self.classes[class].fields.as_slice())
    }

    pub(crate) fn may_be_equal(&self, a: &Type, b: &Type) -> bool {
        let plain = |of: &Type| self.stands_for(of).unwrap_or_else(|| of.clone());
        let is_number = |of: &Type| matches!(of, Type::Int | Type::Float | Type::Bool);
        if a == b || is_number(&plain(a)) && is_number(&plain(b)) {
            return true;
        }
        if let (Some(all), Some(others)) = (self.sides_of(a), self.sides_of(b)) {
            let mut pairs = all.iter().zip(&others);
            return all.len() == others.len() && pairs.all(|(one, other)| self.may_be_equal(one, other));
        }
        let is_union = [a, b].iter().any(|of| matches!(of, Type::Union(_)));
        let mut pairs = a.members().iter().flat_map(|one| b.members().iter().map(move |other| (one, other)));
        plain(a) == plain(b) || is_union && pairs.any(|(one, other)| self.may_be_equal(one, other))
    }

    pub(crate) fn share_record(&mut self, class: ClassId) {
        let is_record = self.infos[large(class.0)].data.is_some_and(|data| data.is_record);
        let is_shared = self.classes[class].fields.iter().all(|field| self.classes.is_shared(&field.kind));
        self.classes.0[large(class.0)].is_shared |= is_record && is_shared;
    }

    pub(crate) fn sides_of(&self, of: &Type) -> Option<Vec<Type>> {
        match of {
            Type::Tuple(all) => Some(all.to_vec()),
            _ => self.record_fields(of).map(|fields| fields.iter().map(|field| field.kind.clone()).collect()),
        }
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn after_made(&mut self, made: ExprId, value: ExprId, span: Span) -> ExprId {
        if self.spot(made).is_some() {
            return value;
        }
        let (local, _) = self.lent(made);
        let starts = self.starts(local, made);
        self.blocked(vec![starts], value, span)
    }

    pub(crate) fn as_tuple(&mut self, made: ExprId) -> ExprId {
        let of = self.of(made);
        if matches!(of, Type::Tuple(_)) {
            return made;
        }
        let Some(all) = self.world.sides_of(&of) else {
            return made;
        };
        let span = self.tree[made].span;
        self.parts_taken(made, &all, &(0..all.len()).collect::<Vec<_>>(), span)
    }

    fn parts_taken(&mut self, made: ExprId, all: &[Type], places: &[usize], span: Span) -> ExprId {
        let (local, read) = self.lent(made);
        let starts = self.starts(local, made);
        let mut parts = Vec::new();
        for at in places {
            let part = self.add(ExprKind::Field(read, *at), all[*at].clone(), span);
            parts.push(self.lend(part));
        }
        self.tuple_of(vec![starts], parts, span)
    }

    fn tuple_of(&mut self, starts: Vec<StmtKind>, parts: Vec<ExprId>, span: Span) -> ExprId {
        let whole = self.tuple_made(parts, span);
        self.blocked(starts, whole, span)
    }

    pub(crate) fn tuple_made(&mut self, parts: Vec<ExprId>, span: Span) -> ExprId {
        let of = Type::Tuple(parts.iter().map(|part| self.of(*part)).collect());
        self.add(ExprKind::Make(parts), of, span)
    }

    pub(crate) fn also_equal(&mut self, whole: ExprId, one: ExprId, other: ExprId) -> Checked<ExprId> {
        let span = self.tree[whole].span;
        let same = self.compared(Compare::Eq, one, other, span)?;
        Ok(self.add(ExprKind::And(whole, same), Type::Bool, span))
    }

    pub(crate) fn both_lent(&mut self, left: ExprId, right: ExprId) -> (Vec<StmtKind>, [ExprId; 2]) {
        let ((a, a_read), (b, b_read)) = (self.lent(left), self.lent(right));
        (vec![self.starts(a, left), self.starts(b, right)], [a_read, b_read])
    }

    pub(crate) fn not_record(&mut self, place: ExprId, of: ExprId) -> Checked<ExprId> {
        let kind = self.of(of);
        if self.world.record_fields(&kind).is_none() {
            return Ok(place);
        }
        let text = format!("the fields of NamedTuple `{kind}` cannot be changed, as in CPython");
        let fix = Fix::help(format!("build a new `{kind}`, or make it a `@dataclass` class"));
        self.fail_with(Code::InvalidAssignment, self.tree[place].span, text, fix)
    }

    pub(crate) fn no_item_set<T>(&mut self, of: &Type, whole: Span, place: Span) -> Checked<T> {
        if self.world.sides_of(of).is_some() {
            let text = "a tuple cannot be changed in place";
            return self.fail_with(Code::InvalidAssignment, whole, text, Fix::help("build a new tuple"));
        }
        self.fail(Code::UnsupportedOperator, place, format!("cannot set an item of {of}"))
    }

    pub(crate) fn tuples_joined(&mut self, left: ExprId, right: ExprId, span: Span) -> Option<ExprId> {
        let (all, others) = (self.world.sides_of(&self.of(left))?, self.world.sides_of(&self.of(right))?);
        let (starts, [a, b]) = self.both_lent(left, right);
        let mut parts = self.fields_of(a, &all, span);
        parts.extend(self.fields_of(b, &others, span));
        Some(self.tuple_of(starts, parts, span))
    }

    pub(crate) fn parts_equal(
        &mut self,
        op: Compare,
        (left, all): (ExprId, &[Type]),
        (right, others): (ExprId, &[Type]),
        span: Span,
    ) -> Checked<ExprId> {
        let (starts, [a_read, b_read]) = self.both_lent(left, right);
        let mut whole = self.literal(&Literal::Bool(true), span)?;
        for (at, (one, other)) in all.iter().zip(others).enumerate() {
            let one = self.add(ExprKind::Field(a_read, at), one.clone(), span);
            let other = self.add(ExprKind::Field(b_read, at), other.clone(), span);
            whole = self.also_equal(whole, one, other)?;
        }
        let found = if op == Compare::NotEq { self.not(whole, span) } else { whole };
        Ok(self.blocked(starts, found, span))
    }

    pub(crate) fn tuple_slice(
        &mut self,
        of: ExprId,
        all: &[Type],
        ends: &[Option<ast::ExprId>],
        span: Span,
    ) -> Checked<ExprId> {
        let mut found: Ends = [None; 3];
        for (end, into) in ends.iter().zip(&mut found) {
            let Some(end) = end else { continue };
            let made = self.expr(*end)?;
            *into = match self.tree[made].kind {
                ExprKind::Literal(Literal::Int(n)) => Some(n),
                ExprKind::Literal(Literal::None) => None,
                _ => {
                    let text =
                        "a tuple has one type for each item, so a slice of it takes numbers written out";
                    return self.fail(Code::UnsupportedOperator, self.exprs[*end].span, text);
                }
            };
        }
        let long = i64::try_from(all.len()).map_err(|_| Failed)?;
        match picked_places(found, long) {
            Some(places) => Ok(self.parts_taken(of, all, &places, span)),
            None => self.fail(Code::InvalidArguments, span, "slice step cannot be zero"),
        }
    }

    pub(crate) fn field_names(&mut self, of: &Type, span: Span) -> Option<ExprId> {
        let names: Vec<Name> = self.world.record_fields(of)?.iter().map(|field| field.name.clone()).collect();
        let parts: Vec<ExprId> = names.iter().map(|name| self.text_literal(name, span)).collect();
        let of = Type::Tuple(parts.iter().map(|_| Type::Str).collect());
        Some(self.add(ExprKind::Make(parts), of, span))
    }

    pub(crate) fn record_sent(
        &mut self,
        made: ExprId,
        name: &str,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if self.world.record_fields(&self.of(made)).is_none() {
            return Ok(None);
        }
        match name {
            "_replace" => self.replaced(made, call, span).map(Some),
            "_asdict" => self.as_dict(made, span).map(Some),
            _ => Ok(None),
        }
    }

    fn as_dict(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let fields = self.world.record_fields(&self.of(made)).ok_or(Failed)?.to_vec();
        let of = Type::union(fields.iter().map(|field| field.kind.clone()).collect::<Vec<_>>());
        let (local, read) = self.lent(made);
        let starts = self.starts(local, made);
        let mut steps = Vec::new();
        for (at, field) in fields.iter().enumerate() {
            let key = self.text_literal(&field.name, span);
            let value = self.add(ExprKind::Field(read, at), field.kind.clone(), span);
            let value = self.fitted(value, &of).ok_or(Failed)?;
            steps.push(Step::of(key).beside(value));
        }
        let dict = self.filled(Many::Dict, steps, vec![Type::Str, of], span)?;
        Ok(self.blocked(vec![starts], dict, span))
    }

    pub(crate) fn replaced(&mut self, made: ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        let class = of.class().ok_or(Failed)?;
        let Shape { fields, rules, .. } = self.world.shape_of(class);
        let (local, read) = self.lent(made);
        let mut out = vec![self.starts(local, made)];
        let mut parts: Vec<Option<ExprId>> = vec![None; fields.len()];
        for word in &call.keywords {
            let at = fields.iter().position(|field| Some(&field.name) == word.name.as_ref());
            let Some(at) = at.filter(|at| rules[*at].is_given) else {
                let shown = word.name.as_deref().unwrap_or("**");
                let text = format!("`{of}` takes no `{shown}`");
                return self.fail(Code::InvalidArguments, self.exprs[word.value].span, text);
            };
            let value = self.expected(word.value, Some(&fields[at].kind))?;
            let shown = fields[at].name.clone();
            let value = self.fits(&shown, &fields[at].kind, &Given { made: value, written: word.value })?;
            let (kept, value_read) = self.kept(value);
            out.push(StmtKind::Set(kept, value));
            parts[at] = Some(value_read);
        }
        for (at, field) in fields.iter().enumerate() {
            if parts[at].is_none() && rules[at].is_given {
                parts[at] = Some(self.add(ExprKind::Field(read, at), field.kind.clone(), span));
            }
        }
        self.made_of_parts(class, parts, out, span)
    }

    pub(crate) fn replace_call(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let [of] = call.args[..] else {
            return self.miscounted("replace", call.args.len(), span);
        };
        let made = self.expr(of)?;
        let class = self.of(made).class();
        let has_own = class.is_some_and(|class| self.world.method(class, "__init__").is_some());
        if self.data_of(&self.of(made)).is_none() || has_own {
            let text = format!("`replace` takes an object of a dataclass, got {}", self.of(made));
            return self.fail(Code::InvalidArgumentType, span, text);
        }
        self.replaced(made, call, span)
    }

    fn copied_parts(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        if self.world.classes.is_shared(&of) {
            return Ok(made);
        }
        let is_data = self.data_of(&of).is_some_and(|(data, _)| !data.is_record);
        let Some(class) = of.class().filter(|_| is_data) else {
            return self.unsupported(&format!("`astuple` of a field that is {of}"), span);
        };
        let fields = self.world.classes[class].fields.clone();
        let (local, read) = self.lent(made);
        let starts = self.starts(local, made);
        let mut parts = Vec::new();
        for (at, field) in fields.into_iter().enumerate() {
            let part = self.add(ExprKind::Field(read, at), field.kind, span);
            parts.push(self.copied_parts(part, span)?);
        }
        Ok(self.tuple_of(vec![starts], parts, span))
    }

    fn data_below(&mut self, made: ExprId, of: &Type, span: Span) -> Checked<ExprId> {
        let class = of.class().ok_or(Failed)?;
        let all = (0..self.world.infos.len()).map(|at| ClassId(small(at)));
        let below: Vec<ClassId> = all
            .filter(|one| self.world.classes.is_below(*one, class))
            .filter(|one| self.world.infos[large(one.0)].data.is_some())
            .collect();
        if !below.is_empty() && self.tested_spot(made).is_none() {
            let text = format!(
                "whether this {of} is a dataclass takes more than one test, and each would work it out again"
            );
            let help = Fix::help("keep the value in a variable first");
            return self.fail_with(Code::InvalidArgumentType, self.tree[made].span, text, help);
        }
        let mut whole = self.literal(&Literal::Bool(false), span)?;
        for one in below {
            let is = self.add(ExprKind::IsClass(made, one), Type::Bool, span);
            whole = self.add(ExprKind::Or(whole, is), Type::Bool, span);
        }
        Ok(self.after_made(made, whole, span))
    }

    pub(crate) fn data_call(&mut self, name: &str, call: &ast::Call, span: Span) -> Checked<Option<ExprId>> {
        match (name, call.args.as_slice()) {
            ("replace", _) => self.replace_call(call, span).map(Some),
            ("astuple", [of]) => {
                let made = self.expr(*of)?;
                self.copied_parts(made, span).map(Some)
            }
            ("is_dataclass", [of]) => {
                let made = self.expr(*of)?;
                let of = self.of(made);
                if matches!(of, Type::Union(_)) {
                    return Ok(None);
                }
                let is_data = self.data_of(&of).is_some() && self.world.record_fields(&of).is_none();
                if !is_data && self.exact_class(made).is_none() && of.class().is_some() {
                    return self.data_below(made, &of, span).map(Some);
                }
                let answer = self.literal(&Literal::Bool(is_data), span)?;
                Ok(Some(self.after_made(made, answer, span)))
            }
            _ => Ok(None),
        }
    }
}
