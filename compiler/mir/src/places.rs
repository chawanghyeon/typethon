use types::syntax::Literal;
use types::syntax::diagnostics::Span;
use types::{ExprId, ExprKind, Hold, LocalId, Mode, Stmt, StmtKind, Type};

use crate::build::Builder;
use crate::{Inside, Operand, Place, Root, StepKind, Value};

impl<'a> Builder<'a> {
    fn is_placed(&self, id: ExprId) -> bool {
        match &self.tree[id].kind {
            ExprKind::Local(_) | ExprKind::Global(_) | ExprKind::Field(..) | ExprKind::Member(_) => true,
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => self.lending(*func),
            ExprKind::Block(_, value) | ExprKind::Set(_, _, value) => self.is_placed(*value),
            _ => false,
        }
    }

    pub(crate) fn lending(&self, func: types::FuncId) -> bool {
        self.program.signatures[types::syntax::diagnostics::large(func.0)].lends
    }

    fn is_choice_of_places(&self, id: ExprId) -> bool {
        match &self.tree[id].kind {
            ExprKind::Choice(_, then, other) => {
                let placed = |one: ExprId| self.is_placed(one) || self.is_choice_of_places(one);
                placed(*then) || placed(*other)
            }
            ExprKind::Block(_, value) | ExprKind::Set(_, _, value) => self.is_choice_of_places(*value),
            _ => false,
        }
    }

    pub(crate) fn place(&mut self, id: ExprId) -> Option<Place> {
        let span = self.tree[id].span;
        let place = self.is_placed(id).then(|| self.placed(id)).flatten()?;
        if span.in_program() {
            self.reads.push((place.clone(), span));
        }
        Some(place)
    }

    fn placed(&mut self, id: ExprId) -> Option<Place> {
        let expr = &self.tree[id];
        match &expr.kind {
            ExprKind::Local(local) => {
                let local = self.part(*local, (id, false));
                self.mark_local(local, id, false);
                Some(self.of_local(local))
            }
            ExprKind::Global(at) => Some(Place { root: Root::Global(*at), path: Vec::new() }),
            ExprKind::Field(of, at) => Some(self.field(*of, *at, expr)),
            ExprKind::Member(of) => Some(self.narrowed(*of, expr)),
            ExprKind::Call(..) | ExprKind::Virtual(..) => Some(self.lent_result(id)),
            ExprKind::Block(stmts, value) => {
                self.inner(stmts);
                let place = self.place(*value);
                self.ends_with_use(stmts, place.as_ref());
                place
            }
            ExprKind::Set(local, value, then) => {
                self.bind(*local, *value, expr.span);
                self.place(*then)
            }
            _ => None,
        }
    }

    fn narrowed(&mut self, of: ExprId, expr: &types::Expr) -> Place {
        if let ExprKind::Member(raw) = self.tree[of].kind
            && matches!(&self.tree[raw].of, Type::To(all) if matches!(**all, Type::Union(_)))
        {
            let base = self.place_or_temp(raw);
            let is_lent = self.kind(&base).lent().is_some();
            return self.member(if is_lent { base.inside(Inside::Lent) } else { base }, &expr.of);
        }
        let base = self.place_or_temp(of);
        if self.tree[of].of.lent().is_some() && self.kind(&base).lent().is_none() {
            return base;
        }
        match &self.tree[of].of {
            Type::To(all) if matches!(**all, Type::Union(_)) => {
                let into = self.made(expr.of.clone(), Hold::Lent, expr.span);
                let seen = Value::Widen(self.tree[of].of.clone(), Operand::Copy(base));
                self.set(into, seen, expr.span);
                Place::local(into)
            }
            Type::Lent(_) | Type::To(_) => base.inside(Inside::Lent),
            _ => self.member(base, &expr.of),
        }
    }

    fn ends_with_use(&mut self, stmts: &[Stmt], place: Option<&Place>) {
        let made = place.and_then(Place::whole_local).filter(|local| {
            let is_set =
                |stmt: &Stmt| matches!(stmt.kind, StmtKind::Set(one, id) if self.part(one, (id, true)) == *local);
            self.locals[types::syntax::diagnostics::large(local.0)].name.is_empty()
                && stmts.iter().any(is_set)
        });
        self.ended_here.extend(made);
        self.used.extend(made);
    }

    fn lent_result(&mut self, id: ExprId) -> Place {
        let expr = &self.tree[id];
        if expr.of == Type::None {
            self.call(id, None);
            let into = self.temp(Type::None, expr.span);
            self.set(into, Value::Use(Operand::Constant(Literal::None)), expr.span);
            return Place::local(into);
        }
        let into = self.made(expr.of.clone(), Hold::Ref, expr.span);
        self.call(id, Some(Place::local(into)));
        self.of_local(into)
    }

    fn field(&mut self, of: ExprId, at: usize, expr: &types::Expr) -> Place {
        if self.is_loose(of) {
            return self.taken(of, at, expr);
        }
        let base = self.place_or_temp(of);
        self.opened(base).inside(Inside::Field(at))
    }

    fn member(&self, base: Place, wanted: &Type) -> Place {
        let mut base = base;
        if let (Type::Union(all), Some(class)) = (self.kind(&base), wanted.class())
            && !all.contains(wanted)
            && let Some(above) =
                all.iter().find(|one| one.class().is_some_and(|above| self.classes().is_below(class, above)))
        {
            base = base.inside(Inside::Member(above.clone()));
        }
        let is_inline = match wanted {
            Type::Bare(..) => true,
            _ => wanted.class().is_some_and(|class| !self.classes()[class].is_open),
        };
        let base = if is_inline { self.opened(base) } else { base };
        base.inside(Inside::Member(wanted.clone()))
    }

    fn is_loose(&self, of: ExprId) -> bool {
        match self.tree[of].kind {
            ExprKind::Field(of, _) => self.is_loose(of),
            _ => !self.is_placed(of) && !self.is_choice_of_places(of),
        }
    }

    fn taken(&mut self, of: ExprId, at: usize, expr: &types::Expr) -> Place {
        let owner = self.place_or_temp(of);
        let class = self.tree[of].of.class().map(|class| &self.classes()[class]);
        let is_kept = class.is_some_and(|class| class.is_open || class.ends.is_some());
        let part = self.opened(owner.clone()).inside(Inside::Field(at));
        let into = self.temp(expr.of.clone(), expr.span);
        let part = if is_kept { Operand::Copy(part) } else { Operand::Move(part) };
        self.set(into, Value::Use(part), expr.span);
        if let Some(owner) = owner.whole_local() {
            self.drop_local(owner, expr.span);
        }
        Place::local(into)
    }

    pub(crate) fn opened(&self, base: Place) -> Place {
        match self.kind(&base) {
            Type::Class(id, _) if self.classes()[id].is_open => base.inside(Inside::Open(id)),
            _ => base,
        }
    }

    fn of_local(&self, local: LocalId) -> Place {
        let place = Place::local(local);
        let hold = self.locals[types::syntax::diagnostics::large(local.0)].hold;
        if hold == Hold::Ref { place.inside(Inside::Deref) } else { place }
    }

    pub(crate) fn place_or_temp(&mut self, id: ExprId) -> Place {
        if let Some(place) = self.place(id) {
            return place;
        }
        if let Some(place) = self.chosen(id) {
            return place;
        }
        let expr = &self.tree[id];
        let into = self.temp(expr.of.clone(), expr.span);
        self.value_into(&Place::local(into), id);
        Place::local(into)
    }

    fn chosen(&mut self, id: ExprId) -> Option<Place> {
        let expr = &self.tree[id];
        if !self.is_choice_of_places(id) || self.classes().is_shared(&expr.of) {
            return None;
        }
        let into = self.made(expr.of.clone(), Hold::Ref, expr.span);
        self.refer_into(into, id);
        Some(self.of_local(into))
    }

    pub(crate) fn bind_for(&mut self, local: LocalId, value: ExprId, of: &Type, span: Span) {
        let held = &self.locals[types::syntax::diagnostics::large(local.0)];
        if held.hold != Hold::Ref || !held.name.is_empty() || !self.may_borrow(of) {
            return self.bind(local, value, span);
        }
        let place = self.place(value).unwrap_or_else(|| self.lasting(value));
        self.set(local, Value::Use(Operand::Refer(place, Mode::Read)), span);
    }

    pub(crate) fn bind(&mut self, local: LocalId, value: ExprId, span: Span) {
        let local = self.part(local, (value, true));
        if self.locals[types::syntax::diagnostics::large(local.0)].hold != Hold::Ref {
            return self.bind_address(local, value, span);
        }
        let used = self.used.len();
        let place = self.place_or_temp(value);
        if self.locals[types::syntax::diagnostics::large(local.0)].name.is_empty() {
            let ended = self.used.split_off(used);
            self.temps.extend(ended);
        }
        self.mark_local(local, value, true);
        self.set(local, Value::Use(Operand::Refer(place, Mode::Read)), span);
    }

    pub(crate) fn bind_address(&mut self, local: LocalId, value: ExprId, span: Span) {
        let is_held = self.kind(&Place::local(local)).lent().is_none();
        let is_named = !self.locals[types::syntax::diagnostics::large(local.0)].name.is_empty();
        match self.tree[value].of.lent() {
            Some(of) if is_held => {
                let made = self.temp(of.clone(), span);
                self.value_into(&Place::local(made), value);
                self.replace(&Place::local(local), Operand::Move(Place::local(made)), span);
            }
            Some(_) => {
                self.assign(&Place::local(local), value, span);
                self.mark_local(local, value, true);
            }
            None if is_named && !self.tree[value].of.is_register() => {
                self.assign(&Place::local(local), value, span);
                self.mark_local(local, value, true);
            }
            None => self.assign(&Place::local(local), value, span),
        }
    }

    pub(crate) fn refer_into(&mut self, into: LocalId, id: ExprId) {
        let expr = &self.tree[id];
        match &expr.kind {
            ExprKind::Choice(test, then, other) => {
                self.forked(*test, |builder, holds| {
                    builder.refer_into(into, if holds { *then } else { *other });
                });
            }
            ExprKind::Block(stmts, value) => {
                self.inner(stmts);
                self.refer_into(into, *value);
            }
            ExprKind::Set(local, value, then) => {
                self.bind(*local, *value, expr.span);
                self.refer_into(into, *then);
            }
            _ => {
                let is_again = self.referred.iter().filter(|(known, _)| *known == into).count() > 1;
                let is_made = is_again && self.owns(id, &|_| false) && !self.is_named(id);
                let place = if is_made { None } else { self.place(id) };
                let place =
                    place.unwrap_or_else(|| if is_again { self.renewed(id) } else { self.lasting(id) });
                if let Some((_, given)) = self.referred.iter().rev().find(|(known, _)| *known == into) {
                    self.mark_local(into, *given, true);
                }
                self.set(into, Value::Use(Operand::Refer(place, Mode::Read)), expr.span);
            }
        }
    }

    fn is_named(&self, id: ExprId) -> bool {
        match &self.tree[id].kind {
            ExprKind::Local(local) => {
                !self.locals[types::syntax::diagnostics::large(local.0)].name.is_empty()
            }
            ExprKind::Member(of) | ExprKind::Into(of) => self.is_named(*of),
            _ => false,
        }
    }

    fn renewed(&mut self, id: ExprId) -> Place {
        let expr = &self.tree[id];
        let made = self.operand(id);
        let into = Place::local(self.hidden(expr.of.clone(), expr.span));
        if let Root::Local(local) = into.root {
            self.lasting.push(local);
        }
        self.step(StepKind::Drop(into.clone()), expr.span);
        self.step(StepKind::Set(into.clone(), Value::Use(made)), expr.span);
        into
    }

    fn lasting(&mut self, id: ExprId) -> Place {
        let expr = &self.tree[id];
        let local = self.hidden(expr.of.clone(), expr.span);
        self.lasting.push(local);
        let into = Place::local(local);
        self.step(StepKind::Drop(into.clone()), expr.span);
        self.value_into(&into, id);
        into
    }

    pub(crate) fn held_long(&mut self, id: ExprId, mode: Mode) -> Option<Place> {
        let is_kept = mode == Mode::Keep || self.tree[id].of.is_register() && mode == Mode::Read;
        let is_wider = matches!(self.tree[id].kind, ExprKind::Into(_));
        (!is_kept).then(|| {
            let lent = if is_wider { self.lent_place(id, mode) } else { self.place(id) };
            lent.unwrap_or_else(|| self.lasting(id))
        })
    }

    pub(crate) fn given(&mut self, id: ExprId, mode: Mode) -> Operand {
        let is_register = self.tree[id].of.is_register();
        match mode {
            Mode::Keep => {
                let made = self.operand(id);
                self.steady(made, id)
            }
            Mode::Read if is_register => self.peeked(id),
            Mode::Read => {
                let place = self.lent_place(id, mode).unwrap_or_else(|| self.place_or_temp(id));
                Operand::Refer(place, mode)
            }
            Mode::Change => {
                let place = self.lent_place(id, mode).unwrap_or_else(|| self.place_or_temp(id));
                Operand::Refer(place, mode)
            }
        }
    }

    pub(crate) fn seen(&mut self, id: ExprId, mode: Mode, is_native: bool) -> Option<Place> {
        let shared = if is_native { 0 } else { self.captured };
        let stays = mode == Mode::Read && self.tree[id].of.is_register() && self.is_own_field(id, shared);
        if stays { self.place(id) } else { None }
    }

    fn is_own_field(&self, id: ExprId, shared: usize) -> bool {
        match &self.tree[id].kind {
            ExprKind::Field(of, _) => self.is_own_field(*of, shared),
            ExprKind::Local(local) => {
                let local = types::syntax::diagnostics::large(self.part(*local, (id, false)).0);
                local >= shared && (local < self.takes || self.locals[local].hold == Hold::Own)
            }
            _ => false,
        }
    }

    pub(crate) fn lent_out(&mut self, id: ExprId) -> Operand {
        let expr = &self.tree[id];
        let place = if self.is_choice_of_places(id) {
            let into = self.made(expr.of.clone(), Hold::Ref, expr.span);
            self.refer_into(into, id);
            self.of_local(into)
        } else {
            self.lent_place(id, Mode::Read).unwrap_or_else(|| self.lasting(id))
        };
        Operand::Refer(place, Mode::Read)
    }

    fn lent_place(&mut self, id: ExprId, mode: Mode) -> Option<Place> {
        let expr = &self.tree[id];
        let ExprKind::Into(inner) = expr.kind else {
            return self.place(id).or_else(|| self.chosen(id));
        };
        let inner = self.as_written(inner);
        let of = &self.tree[inner].of;
        let is_wrapped = mode == Mode::Change && matches!(expr.of, Type::Union(_));
        if is_wrapped || self.classes().is_shared(of) {
            return None;
        }
        let place = self.lent_place(inner, mode)?;
        let value = self.turned(of, &expr.of, Operand::Refer(place.clone(), mode));
        if matches!(value, Value::Use(_)) {
            return Some(place);
        }
        let into = self.made(expr.of.clone(), Hold::Lent, expr.span);
        self.set(into, value, expr.span);
        Some(Place::local(into))
    }

    fn steady(&mut self, made: Operand, id: ExprId) -> Operand {
        let expr = &self.tree[id];
        if matches!(made, Operand::Copy(_)) && !expr.of.is_register() {
            let into = self.temp(expr.of.clone(), expr.span);
            self.set(into, Value::Use(made), expr.span);
            return Operand::Move(Place::local(into));
        }
        made
    }

    pub(crate) fn peeked(&mut self, id: ExprId) -> Operand {
        if let ExprKind::Literal(value) = &self.tree[id].kind {
            return Operand::Constant(value.clone());
        }
        let expr = &self.tree[id];
        if matches!(expr.kind, ExprKind::Local(_)) {
            return Operand::Peek(self.place_or_temp(id));
        }
        let into = self.temp(expr.of.clone(), expr.span);
        self.value_into(&Place::local(into), id);
        Operand::Peek(Place::local(into))
    }

    fn unwrapped(&mut self, place: Place, span: Span) -> Place {
        let member = place.path.iter().position(|step| !matches!(step, Inside::Field(_)));
        let Some(at) =
            member.filter(|at| matches!(place.path[*at], Inside::Member(_)) && *at + 1 < place.path.len())
        else {
            return place;
        };
        let whole = Place { root: place.root, path: place.path[..=at].to_vec() };
        let into = self.temp(self.kind(&whole), span);
        self.set(into, Value::Use(Operand::Move(whole)), span);
        self.unwrapped(Place { root: Root::Local(into), path: place.path[at + 1..].to_vec() }, span)
    }

    pub(crate) fn operand(&mut self, id: ExprId) -> Operand {
        let expr = &self.tree[id];
        if let ExprKind::Literal(value) = &expr.kind {
            return Operand::Constant(value.clone());
        }
        if let ExprKind::Refer(of, mode) = expr.kind {
            return Operand::Refer(self.place_or_temp(of), mode);
        }
        if let ExprKind::Take(of) = expr.kind {
            return Operand::Move(self.place_or_temp(of));
        }
        if let Some(place) = self.place(id) {
            let shared = self.classes().is_shared(&expr.of);
            return if shared {
                Operand::Copy(place)
            } else {
                Operand::Move(self.unwrapped(place, expr.span))
            };
        }
        let into = self.temp(expr.of.clone(), expr.span);
        self.value_into(&Place::local(into), id);
        Operand::Move(Place::local(into))
    }
}
