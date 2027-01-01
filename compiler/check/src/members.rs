use types::syntax::diagnostics::Span;
use types::syntax::{Compare, Literal};
use types::{ExprId, ExprKind, LocalId, Mode, ParamType, Type};

use crate::context::FnCx;
use crate::names::{classes, functions};
use crate::world::World;
use crate::{Checked, Failed};

impl World<'_> {
    pub(crate) fn is_shared_item(&self, of: &Type) -> bool {
        self.args_as(of, classes::LIST)
            .is_some_and(|args| args.iter().all(|item| self.classes.is_shared(item)))
    }

    fn is_looser(&self, name: &str, got: &Type, wanted: &Type) -> bool {
        let (Some(got), Some(wanted)) = (self.args_as(got, name), self.args_as(wanted, name)) else {
            return false;
        };
        let (Some((item, keys)), Some((looser, known))) = (got.split_last(), wanted.split_last()) else {
            return false;
        };
        let is_it = self.is_any(looser) && !self.is_any(item) && self.goes_into_any(item);
        keys == known && (is_it || self.loosens(item, looser))
    }

    pub(crate) fn loosens(&self, got: &Type, wanted: &Type) -> bool {
        match (got, wanted) {
            (Type::Union(all), _) => {
                let fits = |one: &Type| self.fits(one, wanted) || self.loosens(one, wanted);
                all.iter().any(|one| self.loosens(one, wanted)) && all.iter().all(fits)
            }
            (_, Type::Union(all)) => all.iter().any(|one| self.loosens(got, one)),
            _ => ["list", "dict"].iter().any(|name| self.is_looser(name, got, wanted)),
        }
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn by_member(
        &mut self,
        made: ExprId,
        span: Span,
        mut each: impl FnMut(&mut Self, ExprId) -> Checked<ExprId>,
    ) -> Checked<ExprId> {
        let Type::Union(all) = self.of(made) else {
            return each(self, made);
        };
        let (kept, read) = match self.spot(made) {
            Some(_) => (None, made),
            None => {
                let (local, read) = self.lent(made);
                (Some(self.starts(local, made)), read)
            }
        };
        let mut found = Vec::new();
        for one in all.iter() {
            let seen = self.seen_as(read, one.clone());
            found.push((one, each(self, seen)?));
        }
        let joined = self.joined_kinds(&found, span)?;
        let mut whole = None;
        for (one, value) in found.into_iter().rev() {
            let value = self.fitted(value, &joined).ok_or(Failed)?;
            whole = Some(match whole {
                Some(rest) => {
                    let is = self.is_member(read, vec![one.clone()], span);
                    self.add(ExprKind::Choice(is, value, rest), joined.clone(), span)
                }
                None => value,
            });
        }
        let whole = whole.ok_or(Failed)?;
        Ok(match kept {
            Some(kept) => self.blocked(vec![kept], whole, span),
            None => whole,
        })
    }

    fn joined_kinds(&mut self, found: &[(&Type, ExprId)], span: Span) -> Checked<Type> {
        let mut joined = found.first().map(|(_, one)| self.of(*one)).ok_or(Failed)?;
        for (_, one) in found {
            let got = self.of(*one);
            let base = self.one_type(&joined, &got, span)?;
            let is_wider = base.class().is_some() && base != joined && base != got;
            joined = if is_wider { Type::union([joined, got]) } else { base };
        }
        Ok(joined)
    }

    pub(crate) fn either_number(
        &mut self,
        (left, right): (ExprId, ExprId),
        span: Span,
        mut each: impl FnMut(&mut Self, ExprId, ExprId) -> Checked<ExprId>,
    ) -> Option<Checked<ExprId>> {
        if ![left, right].iter().all(|side| self.of(*side).members().iter().all(Type::is_number)) {
            return None;
        }
        if matches!(self.of(left), Type::Union(_)) {
            return Some(self.by_member(left, span, |cx, left| each(cx, left, right)));
        }
        let is_either = matches!(self.of(right), Type::Union(_));
        is_either.then(|| self.by_member(right, span, |cx, right| each(cx, left, right)))
    }

    pub(crate) fn maybe_number(
        &mut self,
        op: Compare,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Option<Checked<ExprId>> {
        let (a, b) = (self.of(left), self.of(right));
        let is_numeric = |one: &Type| one.is_number() || matches!(one, Type::Bool | Type::None);
        let fits = [&a, &b].iter().all(|side| side.members().iter().all(is_numeric));
        let is_union = |of: &Type| matches!(of, Type::Union(_));
        if a == b || !fits || !matches!(op, Compare::Eq | Compare::NotEq) || !(is_union(&a) || is_union(&b)) {
            return None;
        }
        let (starts, [left, right]) = self.both_lent(left, right);
        let (open, other) = if is_union(&a) { (left, right) } else { (right, left) };
        let differs = self.add(ExprKind::Literal(Literal::Bool(op == Compare::NotEq)), Type::Bool, span);
        let made = self.by_member(open, span, |cx, one| {
            let is_none = [one, other].map(|side| cx.of(side) == Type::None);
            if is_none[0] != is_none[1] && !is_union(&cx.of(other)) {
                return Ok(differs);
            }
            cx.compared(op, one, other, span)
        });
        Some(made.map(|made| self.blocked(starts, made, span)))
    }

    pub(crate) fn is_open_union(&self, of: &Type) -> bool {
        matches!(of, Type::Union(all) if !all.contains(&Type::None))
    }

    pub(crate) fn loosest(&mut self, one: &Type, other: &Type) -> Option<Type> {
        self.world.special(self.scope.unit, "Any")?;
        let holds = |name: &str| [one, other].iter().all(|of| self.world.args_as(of, name).is_some());
        let name = ["list", "dict"].into_iter().find(|name| holds(name))?;
        let of = self.world.holds_any(name).ok()?;
        [one, other].iter().all(|one| self.world.loosens(one, &of)).then_some(of)
    }

    pub(crate) fn wider_items(&self, one: &Type, other: &Type) -> Option<Type> {
        let item = |of: &Type| self.world.args_as(of, classes::LIST).and_then(|args| args.first().cloned());
        let (first, second) = (item(one)?, item(other)?);
        let is_wider = |narrow: &Type, wide: &Type| {
            narrow != wide && self.world.classes.is_shared(narrow) && self.world.fits(narrow, wide)
        };
        if is_wider(&first, &second) {
            return Some(other.clone());
        }
        is_wider(&second, &first).then(|| one.clone())
    }

    fn widens_items(&self, made: ExprId, wanted: &Type) -> bool {
        let got = self.of(made);
        let items = |of: &Type| self.world.args_as(of, classes::LIST).and_then(|args| args.first().cloned());
        let (Some(item), Some(wider)) = (items(&got), items(wanted)) else {
            return false;
        };
        let is_wider = item != wider && self.world.classes.is_shared(&item) && self.world.fits(&item, &wider);
        is_wider && self.is_new(made) && !matches!(wider, Type::Lent(_))
    }

    pub(crate) fn loosened(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let (got, span) = (self.of(made), self.tree[made].span);
        if !self.world.loosens(&got, wanted) && !self.widens_items(made, wanted) {
            return None;
        }
        if matches!(got, Type::Union(_)) {
            let turned = |cx: &mut Self, one| cx.fitted(one, wanted).ok_or(Failed);
            return self.by_member(made, span, turned).ok();
        }
        if let Type::Union(all) = wanted {
            let member = all.iter().find(|one| self.world.loosens(&got, one))?.clone();
            let inner = self.loosened(made, &member)?;
            return Some(self.add(ExprKind::Into(inner), wanted.clone(), span));
        }
        let names = [("list", functions::ROWS_AS), ("dict", functions::TABLE_AS)];
        let (name, func) = names.into_iter().find(|(name, _)| self.world.args_as(&got, name).is_some())?;
        let item = self.world.args_as(&got, name)?.last()?.clone();
        let looser = self.world.args_as(wanted, name)?.last()?.clone();
        self.made_by(func, vec![item, looser], vec![made], span)
    }

    pub(crate) fn changes_loosened(&self, made: ExprId, param: &ParamType) -> bool {
        param.mode == Mode::Change && self.world.loosens(&self.of(made), &param.kind)
    }

    pub(crate) fn truth_of(&mut self, is: bool, span: Span) -> ExprId {
        self.add(ExprKind::Literal(Literal::Bool(is)), Type::Bool, span)
    }

    pub(crate) fn read_once(&mut self, made: ExprId) -> (Option<LocalId>, ExprId) {
        if self.spot(made).is_some() {
            return (None, made);
        }
        let (local, read) = self.lent(made);
        (Some(local), read)
    }

    pub(crate) fn with_read(&mut self, local: Option<LocalId>, made: ExprId, test: ExprId) -> ExprId {
        let span = self.tree[made].span;
        local.map_or(test, |local| self.add(ExprKind::Set(local, made, test), Type::Bool, span))
    }
}
