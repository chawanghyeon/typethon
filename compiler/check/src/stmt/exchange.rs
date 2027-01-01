use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as AstKind};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::functions;

impl FnCx<'_, '_> {
    fn is_path(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            AstKind::Name(_) => true,
            AstKind::Attribute(of, _) => self.is_path(*of),
            AstKind::Subscript(of, key) => {
                let is_plain = matches!(self.exprs[*key].kind, AstKind::Name(_)) || self.is_constant(*key);
                is_plain && self.is_path(*of)
            }
            _ => false,
        }
    }

    fn two_of(&self, id: ast::ExprId) -> Option<[ast::ExprId; 2]> {
        match &self.exprs[id].kind {
            AstKind::Tuple(all) => all.as_slice().try_into().ok(),
            _ => None,
        }
    }

    fn may_raise(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            AstKind::Attribute(of, _) => self.may_raise(*of),
            other => matches!(other, AstKind::Subscript(..)),
        }
    }

    fn spot_in(&mut self, id: ast::ExprId) -> Checked<Option<ExprId>> {
        let read = self.expr(id)?;
        let is_field = matches!(self.tree[read].kind, ExprKind::Field(..) | ExprKind::Member(_));
        if let ExprKind::Local(local) = self.tree[read].kind
            && self.is_borrowed(local)
            && large(local.0) >= self.modes.len()
        {
            let name = self.locals[large(local.0)].name.clone();
            let text = format!("cannot move out of `{name}`; it borrows a field or a list element");
            let help = Fix::help(format!("copy it: `copy.deepcopy({name})`"));
            return self.fail_with(Code::MoveOutOfBorrow, self.exprs[id].span, text, help);
        }
        let place = match self.exprs[id].kind {
            AstKind::Attribute(..) if !is_field => return Ok(None),
            AstKind::Subscript(..) => read,
            _ => self.target(id)?,
        };
        if self.world.classes.is_shared(&self.of(place)) || !self.lends(place) {
            return Ok(None);
        }
        self.changeable(place)?;
        Ok(Some(place))
    }

    fn steps_to(&self, id: ast::ExprId, out: &mut Vec<String>) {
        match &self.exprs[id].kind {
            AstKind::Attribute(of, name) => {
                self.steps_to(*of, out);
                out.push(format!(".{name}"));
            }
            AstKind::Subscript(of, key) => {
                self.steps_to(*of, out);
                let is_fixed = self.is_constant(*key);
                let key = self.world.text(self.scope.unit, *key);
                out.push(if is_fixed { format!("[{key}") } else { String::new() });
            }
            _ => out.push(self.world.text(self.scope.unit, id).to_owned()),
        }
    }

    fn apart_from(&mut self, sides: [ast::ExprId; 2], span: Span) -> Checked<()> {
        let [first, second] = sides.map(|side| {
            let mut steps = Vec::new();
            self.steps_to(side, &mut steps);
            steps
        });
        let differs = |(a, b): (&String, &String)| !a.is_empty() && !b.is_empty() && a != b;
        if first.len() == second.len() || first.iter().zip(&second).any(differs) {
            return Ok(());
        }
        let text = format!("this swap changes two places of `{}` that may overlap", first[0]);
        let help = Fix::help("work out one of the two in a variable first");
        self.fail_with(Code::BorrowConflict, span, text, help)
    }

    fn swapped(&mut self, sides: [ast::ExprId; 2], span: Span) -> Checked<Option<Vec<StmtKind>>> {
        let (Some(first), Some(second)) = (self.spot_in(sides[0])?, self.spot_in(sides[1])?) else {
            return Ok(None);
        };
        let of = self.of(first);
        if of != self.of(second) {
            return Ok(None);
        }
        self.apart_from(sides, span)?;
        let find = self.world.library_for(functions::RAW_SPOT, vec![of.clone()])?;
        let result = self.result_of(find, span)?;
        let mut out = Vec::new();
        let mut spots = Vec::new();
        for place in [first, second] {
            let spot = self.add(ExprKind::Call(find, vec![place]), result.clone(), span);
            let (local, read) = self.kept(spot);
            out.push(StmtKind::Set(local, spot));
            spots.push(read);
        }
        let swap = self.world.library_for(functions::SWAPPED, vec![of])?;
        self.result_of(swap, span)?;
        out.push(StmtKind::Expr(self.add(ExprKind::Call(swap, spots), Type::None, span)));
        let known = [second, first].map(|place| self.known_of(place));
        self.changed(first);
        self.changed(second);
        for (place, known) in [first, second].into_iter().zip(known) {
            self.now_known(place, known);
        }
        Ok(Some(out))
    }

    pub(super) fn exchanged(
        &mut self,
        targets: &[ast::ExprId],
        value: ast::ExprId,
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        match self.taken_together(targets, value, span)? {
            None => self.exchanged_two(targets, value, span),
            out => Ok(out),
        }
    }

    fn exchanged_two(
        &mut self,
        targets: &[ast::ExprId],
        value: ast::ExprId,
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let into = targets.first().filter(|_| targets.len() == 1).and_then(|target| self.two_of(*target));
        let (Some([name, place]), Some([old, new])) = (into, self.two_of(value)) else {
            return Ok(None);
        };
        let text = |id: ast::ExprId| self.world.text(self.scope.unit, id);
        let is_name = |id: ast::ExprId| matches!(self.exprs[id].kind, AstKind::Name(_));
        let (is_taken, is_crossed) = (text(place) == text(old), text(name) == text(new));
        if !is_taken || !self.is_path(place) {
            return Ok(None);
        }
        if is_crossed && self.is_path(name) {
            let is_plain = is_name(name) && is_name(place);
            return if is_plain { Ok(None) } else { self.swapped([old, new], span) };
        }
        if is_name(place) || text(place) == text(new) {
            Ok(None)
        } else {
            self.taken([name, place, new], value, span)
        }
    }

    fn taken_together(
        &mut self,
        targets: &[ast::ExprId],
        value: ast::ExprId,
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let all = self.fields_emptied(targets, value);
        let (names, narrowed) = (self.names.clone(), self.narrowed.clone());
        let mut out = Vec::new();
        for one in &all {
            let Some(made) = self.taken(*one, value, span)? else {
                (self.names, self.narrowed) = (names, narrowed);
                return Ok(None);
            };
            out.extend(made);
        }
        Ok((!all.is_empty()).then_some(out))
    }

    fn fields_emptied(&self, targets: &[ast::ExprId], value: ast::ExprId) -> Vec<[ast::ExprId; 3]> {
        let ([target], AstKind::Tuple(given)) = (targets, &self.exprs[value].kind) else {
            return Vec::new();
        };
        let AstKind::Tuple(into) = &self.exprs[*target].kind else {
            return Vec::new();
        };
        let (count, text) = (into.len() / 2, |id: ast::ExprId| self.world.text(self.scope.unit, id));
        if count < 2 || into.len() != given.len() || into.len() % 2 != 0 {
            return Vec::new();
        }
        let (names, places) = into.split_at(count);
        let (old, new) = given.split_at(count);
        let is_kept = places.iter().enumerate().all(|(at, one)| {
            let is_apart = places[..at].iter().all(|before| text(*before) != text(*one));
            is_apart && text(*one) == text(old[at]) && self.is_field_beside(*one, names)
        });
        let is_named = names.iter().all(|id| self.exprs[*id].name().is_some());
        let is_fixed = new.iter().all(|id| matches!(self.exprs[*id].kind, AstKind::Literal(_)));
        let rows = names.iter().zip(places).zip(new).map(|((name, place), new)| [*name, *place, *new]);
        rows.filter(|_| is_kept && is_named && is_fixed).collect()
    }

    fn is_field_beside(&self, id: ast::ExprId, names: &[ast::ExprId]) -> bool {
        let AstKind::Attribute(of, _) = &self.exprs[id].kind else {
            return false;
        };
        let root = self.exprs[*of].name();
        root.is_some_and(|root| names.iter().all(|one| self.exprs[*one].name() != Some(root)))
    }

    fn known_of(&self, place: ExprId) -> Option<Type> {
        self.spot(place).and_then(|spot| self.narrowed.get(&spot)).cloned()
    }

    fn now_known(&mut self, place: ExprId, known: Option<Type>) {
        if let (Some(spot), Some(known)) = (self.spot(place), known) {
            self.narrowed.insert(spot, known);
        }
    }

    fn taken(
        &mut self,
        [name, place, new]: [ast::ExprId; 3],
        value: ast::ExprId,
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let Some(before) = self.spot_in(place)? else {
            return Ok(None);
        };
        let of = &self.of(before);
        let mut out = Vec::new();
        if self.may_raise(place) {
            let find = self.world.library_for(functions::RAW_SPOT, vec![of.clone()])?;
            let result = self.result_of(find, span)?;
            out.push(StmtKind::Expr(self.add(ExprKind::Call(find, vec![before]), result, span)));
        }
        let made = self.expected(new, Some(of))?;
        let Some(new) = self.fitted(made, of) else {
            return Ok(None);
        };
        let spot = self.spot_in(place)?.ok_or(Failed)?;
        let func = self.world.library_for(functions::EXCHANGED, vec![of.clone()])?;
        let result = self.result_of(func, span)?;
        let known = self.known_of(spot);
        let old = self.add(ExprKind::Call(func, vec![spot, new]), result, span);
        self.now_holds(spot, made);
        let (kept, read) = self.kept(old);
        out.push(StmtKind::Set(kept, old));
        let read = known.map_or(read, |known| self.seen_as(read, known));
        out.extend(self.set_made(name, read, value)?);
        Ok(Some(out))
    }
}
