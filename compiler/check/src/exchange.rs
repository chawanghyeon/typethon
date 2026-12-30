use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind as AstKind};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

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

    fn swapped(&mut self, sides: [ast::ExprId; 2], span: Span) -> Checked<Option<Vec<StmtKind>>> {
        let (Some(first), Some(second)) = (self.spot_in(sides[0])?, self.spot_in(sides[1])?) else {
            return Ok(None);
        };
        let of = self.of(first);
        if of != self.of(second) {
            return Ok(None);
        }
        let find = self.world.library_for("raw_spot", vec![of.clone()])?;
        let result = self.result_of(find, span)?;
        let mut out = Vec::new();
        let mut spots = Vec::new();
        for place in [first, second] {
            let spot = self.add(ExprKind::Call(find, vec![place]), result.clone(), span);
            let (local, read) = self.kept(spot);
            out.push(StmtKind::Set(local, spot));
            spots.push(read);
        }
        let swap = self.world.library_for("swapped", vec![of])?;
        self.result_of(swap, span)?;
        out.push(StmtKind::Expr(self.add(ExprKind::Call(swap, spots), Type::None, span)));
        self.changed(first);
        self.changed(second);
        Ok(Some(out))
    }

    pub(crate) fn exchanged(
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
            let find = self.world.library_for("raw_spot", vec![of.clone()])?;
            let result = self.result_of(find, span)?;
            out.push(StmtKind::Expr(self.add(ExprKind::Call(find, vec![before]), result, span)));
        }
        let made = self.expected(new, Some(of))?;
        let Some(new) = self.fitted(made, of) else {
            return Ok(None);
        };
        let spot = self.spot_in(place)?.ok_or(Failed)?;
        let func = self.world.library_for("exchanged", vec![of.clone()])?;
        let result = self.result_of(func, span)?;
        let old = self.add(ExprKind::Call(func, vec![spot, new]), result, span);
        let (kept, read) = self.kept(old);
        out.push(StmtKind::Set(kept, old));
        out.extend(self.set_to(name, read, value)?);
        Ok(Some(out))
    }
}
