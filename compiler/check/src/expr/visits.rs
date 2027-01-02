use types::syntax::diagnostics::{Span, large};
use types::syntax::{Literal, Name};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::class::keyed::Keyed;

impl FnCx<'_, '_> {
    pub(crate) fn visits(&mut self, visitor: ExprId, value: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(value);
        match &of {
            Type::Lent(inner) | Type::To(inner) => {
                let seen = self.add(ExprKind::Member(value), (**inner).clone(), span);
                self.visits(visitor, seen, span)
            }
            Type::Part(_) => {
                let seen = self.add(ExprKind::Member(value), of.plain().clone(), span);
                self.visits(visitor, seen, span)
            }
            Type::None => self.informed(visitor, "on_none", (Vec::new(), Vec::new()), span),
            Type::Bool | Type::Int | Type::Float | Type::Str => {
                self.informed(visitor, &format!("on_{of}"), (Vec::new(), vec![value]), span)
            }
            Type::Union(_) => self.by_member(value, span, |cx, one| cx.visits(visitor, one, span)),
            Type::Tuple(all) if !self.takes_whole_tuples(visitor) => {
                self.visits_parts(visitor, value, all, span)
            }
            Type::Tuple(_) => self.informed(visitor, "on_whole_tuple", (vec![of.clone()], vec![value]), span),
            _ => self.visits_object(visitor, value, &of, span),
        }
    }

    fn takes_whole_tuples(&self, visitor: ExprId) -> bool {
        self.of(visitor)
            .class()
            .is_some_and(|class| self.world.find_method(class, "on_whole_tuple").is_some())
    }

    fn visits_object(&mut self, visitor: ExprId, value: ExprId, of: &Type, span: Span) -> Checked<ExprId> {
        if let Some(name) = self.visited_whole(visitor, of) {
            return self.informed(visitor, name, (vec![of.clone()], vec![value]), span);
        }
        if self.world.stands_for(of).is_some() {
            let plain = self.plain(value)?;
            return self.visits(visitor, plain, span);
        }
        if let Some(fields) = self.world.record_fields(of) {
            let all: Vec<Type> = fields.iter().map(|field| field.kind.clone()).collect();
            return self.visits_parts(visitor, value, &all, span);
        }
        if let Some(keyed) = self.world.keyed(of) {
            return self.visits_keys(visitor, value, &keyed, span);
        }
        let name = self.visited_as(visitor, of).unwrap_or_else(|| "on_other".to_owned());
        self.informed(visitor, &name, (vec![of.clone()], vec![value]), span)
    }

    fn visited_whole(&self, visitor: ExprId, of: &Type) -> Option<&'static str> {
        let (class, own) = (self.of(visitor).class()?, of.class()?);
        let info = &self.world.infos[large(own.0)];
        let is_open = self.world.classes[own].is_open;
        let shows =
            info.data.is_some_and(|data| data.shows) && self.world.find_method(own, "__repr__").is_none();
        let name = if self.world.members_of(own).is_some() {
            "on_enum"
        } else if self.world.record_fields(of).is_some() {
            "on_record"
        } else if shows && !is_open && self.world.keyed(of).is_none() {
            "on_dataclass"
        } else {
            return None;
        };
        self.world.find_method(class, name).map(|_| name)
    }

    pub(crate) fn visits_fields(&mut self, visitor: ExprId, value: ExprId, span: Span) -> Checked<ExprId> {
        let (mut body, value) = self.held_place(value);
        for (at, name, kind) in self.parts(&self.of(value), |rule| rule.shows) {
            let label = self.text_literal(&name.unwrap_or_else(|| "".into()), span);
            body.push(StmtKind::Expr(self.informed(visitor, "on_field", (Vec::new(), vec![label]), span)?));
            let part = self.part(value, at, &kind, span);
            body.push(StmtKind::Expr(self.visits(visitor, part, span)?));
        }
        let end = self.literal(&Literal::None, span)?;
        Ok(self.blocked(body, end, span))
    }

    fn visited_as(&self, visitor: ExprId, of: &Type) -> Option<String> {
        let class = self.of(visitor).class()?;
        let lineage = self.world.lineage(self.world.infos[large(of.class()?.0)].decl);
        let known = lineage.into_iter().filter(|at| !self.world.class_decls[*at].in_program());
        let mut names = known.map(|at| format!("on_{}", self.world.class_decls[at].decl.name));
        names.find(|name| self.world.find_method(class, name).is_some())
    }

    fn informed(
        &mut self,
        visitor: ExprId,
        name: &str,
        (kinds, args): (Vec<Type>, Vec<ExprId>),
        span: Span,
    ) -> Checked<ExprId> {
        let class = self.of(visitor).class().ok_or(Failed)?;
        let func = self.world.method_with(class, name, kinds).ok_or(Failed)?;
        self.send(func, visitor, args, span)
    }

    fn visits_parts(&mut self, visitor: ExprId, value: ExprId, all: &[Type], span: Span) -> Checked<ExprId> {
        let (mut body, value) = self.held_place(value);
        body.push(StmtKind::Expr(self.informed(visitor, "on_parts", (Vec::new(), Vec::new()), span)?));
        for (at, (one, number)) in all.iter().zip(0..).enumerate() {
            let place = self.literal_int(number, span);
            body.push(StmtKind::Expr(self.informed(visitor, "on_part", (Vec::new(), vec![place]), span)?));
            let part = self.add(ExprKind::Field(value, at), one.clone(), span);
            body.push(StmtKind::Expr(self.visits(visitor, part, span)?));
        }
        let count = self.literal_int(i64::try_from(all.len()).map_err(|_| Failed)?, span);
        let end = self.informed(visitor, "on_parts_end", (Vec::new(), vec![count]), span)?;
        Ok(self.blocked(body, end, span))
    }

    fn held_place(&mut self, value: ExprId) -> (Vec<StmtKind>, ExprId) {
        if self.spot(value).is_some() {
            return (Vec::new(), value);
        }
        let (local, read) = self.lent(value);
        (vec![self.starts(local, value)], read)
    }

    fn visits_keys(&mut self, visitor: ExprId, value: ExprId, keyed: &Keyed, span: Span) -> Checked<ExprId> {
        let (mut body, value) = self.held_place(value);
        let order = self.key_place(value, keyed, 0, span);
        let order = self.informed(visitor, "on_keys", (Vec::new(), vec![order]), span)?;
        let (local, order_read) = self.kept(order);
        body.push(StmtKind::Set(local, order));
        body.extend(self.each_key(order_read, keyed, span, |cx, at| {
            let key = cx.text_literal(&keyed.fields[at].name, span);
            let label = cx.informed(visitor, "on_key", (Vec::new(), vec![order_read, key]), span)?;
            let part = cx.key_place(value, keyed, at, span);
            let part = cx.seen_as(part, keyed.known(at));
            Ok(vec![StmtKind::Expr(label), StmtKind::Expr(cx.visits(visitor, part, span)?)])
        })?);
        let end = self.informed(visitor, "on_keys_end", (Vec::new(), vec![order_read]), span)?;
        Ok(self.blocked(body, end, span))
    }

    pub(crate) fn raw_taken(&mut self, reader: ExprId, holder: ExprId, span: Span) -> Checked<ExprId> {
        let wanted = self.item_kept_in(holder)?;
        self.taken_as(reader, &wanted, span)
    }

    fn taken_as(&mut self, reader: ExprId, wanted: &Type, span: Span) -> Checked<ExprId> {
        let (name, kinds) = match wanted {
            Type::None => (Name::from("none"), Vec::new()),
            Type::Bool | Type::Int | Type::Float | Type::Str => (wanted.to_string().into(), Vec::new()),
            Type::Tuple(all) => return self.tuple_taken(reader, all, span),
            Type::Union(all) => return self.union_taken(reader, (wanted, all), span),
            _ if self.world.keyed(wanted).is_some() => ("keys".into(), vec![wanted.clone()]),
            _ => {
                let info = &self.world.infos[large(wanted.class().ok_or(Failed)?.0)];
                (self.world.class_decls[info.decl].decl.name.clone(), info.args.clone())
            }
        };
        self.informed(reader, &format!("take_{name}"), (kinds, Vec::new()), span)
    }

    fn tuple_taken(&mut self, reader: ExprId, all: &[Type], span: Span) -> Checked<ExprId> {
        let mut parts = Vec::new();
        for (one, at) in all.iter().zip(0..) {
            let place = self.literal_int(at, span);
            let start = self.informed(reader, "take_part", (Vec::new(), vec![place]), span)?;
            let part = self.taken_as(reader, one, span)?;
            parts.push(self.blocked(vec![StmtKind::Expr(start)], part, span));
        }
        let whole = self.add(ExprKind::Make(parts), Type::Tuple(all.into()), span);
        let (local, read) = self.kept(whole);
        let end = self.informed(reader, "take_parts_end", (Vec::new(), Vec::new()), span)?;
        Ok(self.blocked(vec![StmtKind::Set(local, whole), StmtKind::Expr(end)], read, span))
    }

    fn union_taken(&mut self, reader: ExprId, (whole, all): (&Type, &[Type]), span: Span) -> Checked<ExprId> {
        let (last, rest) = all.split_last().ok_or(Failed)?;
        let last = self.taken_as(reader, last, span)?;
        let mut out = self.add(ExprKind::Into(last), whole.clone(), span);
        for one in rest.iter().rev() {
            let name = self.kind_name(one);
            let name = self.text_literal(&name, span);
            let is = self.informed(reader, "sees", (Vec::new(), vec![name]), span)?;
            let read = self.taken_as(reader, one, span)?;
            out = self.picked_member(is, read, out);
        }
        Ok(out)
    }

    pub(crate) fn read_at_once(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let ExprKind::Call(func, args) = &self.tree[made].kind else {
            return None;
        };
        let (func, args, span) = (*func, args.clone(), self.tree[made].span);
        let holder = args.first().and_then(|one| self.of(*one).class());
        let typed = self.world.typed_twin(func, holder, wanted)?;
        let result = self.result_of(typed, span).ok()?;
        Some(self.add(ExprKind::Call(typed, args), result, span))
    }
}
