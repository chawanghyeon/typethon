use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, Type};

use crate::Checked;
use crate::context::FnCx;

const NO_VALUE: &str = "this call returns None and has no value to store";

const ALONE: &str = "write the call on a line of its own, and read what it changes after it";

impl FnCx<'_, '_> {
    pub(crate) fn has_value(&mut self, id: ast::ExprId, made: ExprId) -> Checked<ExprId> {
        self.stored_value(id, made, None)
    }

    pub(crate) fn note_empty(&mut self, sides: [(ast::ExprId, ExprId); 2]) {
        for (id, made) in sides {
            if self.of(made) == Type::None && matches!(self.exprs[id].kind, Ast::Call(_)) {
                self.empty.insert(self.exprs[id].span.start);
            }
        }
    }

    fn empty_in(&self, id: ast::ExprId) -> Option<ast::ExprId> {
        match self.exprs[id].kind {
            Ast::Choice { then, other, .. } => self.empty_in(then).or_else(|| self.empty_in(other)),
            Ast::Call(_) => self.empty.contains(&self.exprs[id].span.start).then_some(id),
            _ => None,
        }
    }

    fn calls_a_value(&mut self, id: ast::ExprId) -> bool {
        let Ast::Call(call) = &self.exprs[id].kind else { return false };
        let callee = call.callee;
        let is_name = self.exprs[callee].name().is_some();
        let of = if is_name { self.quiet_type(callee) } else { Type::Unknown };
        matches!(of, Type::Func(_)) || self.world.classes.is_closure(&of)
    }

    fn stored_value(&mut self, id: ast::ExprId, made: ExprId, alone: Option<Edit>) -> Checked<ExprId> {
        let id = match self.exprs[id].kind {
            Ast::Call(_) if self.of(made) == Type::None => id,
            Ast::Choice { .. } if let Some(side) = self.empty_in(id) => side,
            _ => return Ok(made),
        };
        if !self.exprs[id].span.in_program() {
            return Ok(made);
        }
        let fix = match alone {
            Some(edit) => Fix::unsafe_one(ALONE, vec![edit]),
            None => Fix::help(ALONE),
        };
        self.fail_with(Code::InvalidAssignment, self.exprs[id].span, NO_VALUE, fix)
    }

    pub(crate) fn made_for(
        &mut self,
        targets: &[ast::ExprId],
        (value, wanted): (ast::ExprId, Option<&Type>),
    ) -> Checked<ExprId> {
        let is_apart = |id: &ast::ExprId| matches!(self.exprs[*id].kind, Ast::Tuple(_) | Ast::List(_));
        let is_range =
            matches!(&self.exprs[value].kind, Ast::Call(call) if self.is_builtin(call.callee, "range"));
        if is_range && targets.len() == 1 && targets.iter().all(is_apart) {
            return self.collected(ast::Many::List, value, None, self.exprs[value].span);
        }
        self.expected(value, wanted)
    }

    pub(crate) fn given_value(
        &mut self,
        targets: &[ast::ExprId],
        value: ast::ExprId,
        made: ExprId,
    ) -> Checked<ExprId> {
        let text = |id: ast::ExprId| self.world.input.sources.text(self.exprs[id].span);
        let changed = match &self.exprs[value].kind {
            Ast::Call(call) => match self.exprs[call.callee].kind {
                Ast::Attribute(of, _) => Some(of),
                _ => None,
            },
            _ => None,
        };
        let alone = match (targets, changed) {
            ([target], Some(changed)) if text(*target) == text(changed) => {
                let (from, to) = (self.exprs[*target].span, self.exprs[value].span);
                Some(Edit { span: Span { end: to.start, ..from }, text: String::new() })
            }
            _ => None,
        };
        if self.of(made) == Type::None && self.calls_a_value(value) {
            return Ok(made);
        }
        self.stored_value(value, made, alone)
    }
}
