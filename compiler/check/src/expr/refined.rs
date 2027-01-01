use resolve::Bound;
use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast};
use types::{Constant, ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::stmt::narrow::{Known, Sides};
use crate::{Checked, Failed};
use declare::func::funcs::Scope;
use declare::kind::kinds::annotated;
use declare::kind::refined::constant;

impl FnCx<'_, '_> {
    pub(crate) fn slot(&self, id: ExprId) -> Type {
        self.known.get(&id).cloned().unwrap_or_else(|| self.of(id))
    }

    pub(crate) fn told_of(&self, id: ExprId) -> Type {
        if let Some(of) = self.tested.get(&id).or_else(|| self.known.get(&id)) {
            return of.clone();
        }
        match &self.tree[id].kind {
            ExprKind::Literal(value) => match Constant::of(value) {
                Some(value) => Type::values(vec![value]),
                None => self.of(id),
            },
            ExprKind::Choice(_, then, other) => Type::union([self.told_of(*then), self.told_of(*other)]),
            ExprKind::Block(_, of) | ExprKind::Set(_, _, of) | ExprKind::Copy(of) => self.told_of(*of),
            ExprKind::Into(of) if matches!(self.tree[id].of, Type::Union(_)) => self.told_of(*of),
            ExprKind::Make(parts) if matches!(self.tree[id].of, Type::Tuple(_)) => {
                Type::Tuple(parts.iter().map(|part| self.told_of(*part)).collect())
            }
            _ => self.of(id),
        }
    }

    pub(crate) fn as_part(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let is_free = !self.scope.in_program() && self.of(made) == *wanted.plain();
        (is_free || self.world.fits(&self.told_of(made), wanted)).then_some(made)
    }

    pub(super) fn both_erased(&mut self, left: ExprId, right: ExprId) -> (ExprId, ExprId) {
        let (a, b) = (self.of(left), self.of(right));
        let is_mixed = a != b && a.class().is_some() && self.world.erased(&a) == self.world.erased(&b);
        if is_mixed { (self.erased_expr(left), self.erased_expr(right)) } else { (left, right) }
    }

    pub(super) fn seen_like(&mut self, made: ExprId, other: ExprId) -> ExprId {
        let (got, wanted) = (self.of(made), self.of(other));
        let is_class = got != wanted && got.class().is_some();
        if !is_class || self.world.erased(&got) != self.world.erased(&wanted) {
            return made;
        }
        let span = self.tree[made].span;
        self.tree.add(ExprKind::Member(made), wanted, span)
    }

    pub(crate) fn kept_told(&mut self, target: types::syntax::ExprId, made: ExprId, read: ExprId) {
        let local = self.exprs[target].name().and_then(|name| self.names.get(name));
        let kind = local.map(|local| &self.locals[large(local.0)].kind);
        if kind.is_some_and(|kind| self.world.erased(kind) != *kind) {
            let told = self.told_of(made);
            self.known.insert(read, told);
        }
    }

    pub(super) fn erased_expr(&mut self, made: ExprId) -> ExprId {
        let of = self.of(made);
        let plain = self.world.erased(&of);
        let span = self.tree[made].span;
        if of == plain { made } else { self.tree.add(ExprKind::Member(made), plain, span) }
    }

    pub(crate) fn seen_part(&mut self, id: ExprId, kind: Type) -> ExprId {
        let expr = self.tree[id].clone();
        let made = self.tree.add(expr.kind, expr.of, expr.span);
        if let Some(known) = self.known.get(&id).cloned() {
            self.known.insert(made, known);
        }
        self.tested.insert(made, kind);
        made
    }

    pub(crate) fn made_new_type(
        &mut self,
        (unit, id): (usize, ast::ExprId),
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let wanted = annotated(self.world, &Scope { unit, ..Scope::default() }, id)?;
        let [only] = call.args[..] else {
            let text = format!("`{wanted}` takes one value, got {}", call.args.len());
            return self.fail(Code::InvalidArguments, span, text);
        };
        let made = self.expected(only, Some(wanted.plain()))?;
        let got = self.of(made);
        let Some(made) = self.fitted(made, wanted.plain()) else {
            let text = format!("argument 1 of `{wanted}` must be {}, got {got}", wanted.plain());
            return self.fail(Code::InvalidArgumentType, self.exprs[only].span, text);
        };
        let made = self.add(ExprKind::Block(Vec::new(), made), wanted, span);
        Ok(made)
    }

    fn constants_in(&self, id: ast::ExprId) -> Option<Vec<Constant>> {
        let written = match &self.exprs[id].kind {
            Ast::Name(name) if !self.is_variable(name) => match self.world.bound(self.scope.unit, name)? {
                (unit, Bound::Value(at)) => {
                    let value = self.world.units[unit].found.values.get(at).filter(|value| !value.changes)?;
                    (&self.world.units[unit].module.exprs, value.written)
                }
                _ => return None,
            },
            _ => (self.exprs, id),
        };
        let (exprs, id) = written;
        match &exprs[id].kind {
            Ast::Tuple(all) | Ast::List(all) | Ast::Set(all) => {
                all.iter().map(|one| constant(exprs, *one)).collect()
            }
            _ => constant(exprs, id).map(|one| vec![one]),
        }
    }

    pub(crate) fn values_known(&self, made: ExprId, all: &[Constant]) -> Sides {
        let Some(spot) = self.tested_spot(made) else {
            return Sides::default();
        };
        let (told, wanted) = (self.told_of(made), Type::values(all.to_vec()));
        let mut members = told.members().iter();
        let Some(member) = members.find(|one| one.plain() == wanted.plain()).cloned() else {
            return Sides::default();
        };
        let Some(known) = member.constants() else {
            return (vec![(spot, wanted)], Known::new());
        };
        let (yes, no): (Vec<_>, Vec<_>) = known.iter().cloned().partition(|one| all.contains(one));
        let rest = told.without(|one| *one == member);
        (vec![(spot.clone(), Type::values(yes))], vec![(spot, Type::union([rest, Type::values(no)]))])
    }

    pub(crate) fn value_test(&mut self, left: ast::ExprId, op: Compare, right: ast::ExprId) -> Option<Sides> {
        let is_open = matches!(op, Compare::In | Compare::NotIn);
        let (of, all) = match self.constants_in(right) {
            Some(all) => (left, all),
            None if is_open => return None,
            None => match self.constants_in(left) {
                Some(all) => (right, all),
                None => return self.members_shared(left, op, right),
            },
        };
        if !matches!(self.exprs[of].kind, Ast::Name(_) | Ast::Attribute(..)) || all.is_empty() {
            return None;
        }
        let errors = self.world.errors.len();
        let made = self.expr(of).ok();
        self.world.errors.truncate(errors);
        let (yes, no) = self.values_known(made?, &all);
        Some(if matches!(op, Compare::Eq | Compare::In) { (yes, no) } else { (no, yes) })
    }

    fn members_shared(&mut self, left: ast::ExprId, op: Compare, right: ast::ExprId) -> Option<Sides> {
        if !matches!(self.exprs[left].kind, Ast::Name(_)) || !matches!(self.exprs[right].kind, Ast::Name(_)) {
            return None;
        }
        let errors = self.world.errors.len();
        let (one, other) = (self.expr(left).ok(), self.expr(right).ok());
        self.world.errors.truncate(errors);
        let (one, other) = (one?, other?);
        let shared = self.world.shared_members(&self.of(one), &self.of(other))?;
        let yes = vec![(self.tested_spot(one)?, shared)];
        Some(if op == Compare::Eq { (yes, Known::new()) } else { (Known::new(), yes) })
    }
    fn other_parts(&mut self, got: &Type, wanted: &Type, span: Span) -> Option<Failed> {
        let plain = self.world.erased(wanted);
        let is_same =
            |one: &Type| self.world.erased(one) == plain || plain.members().contains(&self.world.erased(one));
        if got == wanted || !is_same(got) {
            return None;
        }
        let erased = self.world.erased(got);
        let wanted = wanted.members().iter().find(|one| self.world.erased(one) == erased).unwrap_or(wanted);
        let text = format!("this is {got}, which does not fit {wanted}");
        let help = Fix::help(format!(
            "take {got} there, or give it a value made as {wanted}, whose parts are checked"
        ));
        self.world.error_with(Code::InvalidAssignment, span, text, help);
        Some(Failed)
    }

    pub(crate) fn not_a_part(&mut self, got: &Type, wanted: &Type, span: Span) -> Option<Failed> {
        if let Some(failed) = self.not_fitting((got, wanted), span) {
            return Some(failed);
        }
        let part = match wanted.members().iter().find(|one| matches!(one, Type::Part(_))) {
            Some(part) => part,
            None => return self.other_parts(got, wanted, span),
        };
        let is_same = got.plain() == part.plain();
        let (text, fix) = match part.constants() {
            Some(_) if is_same => {
                let shown = match got.constants() {
                    Some([only]) => only.to_string(),
                    _ => got.to_string(),
                };
                let text = format!("{shown} is not known to be one of the values of {wanted}");
                (
                    text,
                    Fix::help(
                        "write one of the values, or compare the value with them in `==` tests or a `match`, which narrow it",
                    ),
                )
            }
            None if is_same => {
                let text =
                    format!("{} is not a `{part}`, a type of its own over {}", part.plain(), part.plain());
                let written = self.world.input.sources.text(span);
                let made = format!("{part}({written})");
                let edit = Edit { span, text: made.clone() };
                (text, Fix::unsafe_one(format!("make it one: `{made}`"), vec![edit]))
            }
            _ => return None,
        };
        self.world.error_with(Code::InvalidAssignment, span, text, fix);
        Some(Failed)
    }
}
