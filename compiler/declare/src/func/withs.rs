use types::syntax::{ExprId, ExprKind, Function, Literal, Stmt, StmtKind};

use crate::func::funcs::has;
use crate::func::goes::{falls_off, has_yield};
use crate::read::flow::each_stmt;
use crate::world::World;
use resolve::Bound;

pub const EXIT: &str = "__exit__";

pub const EXIT_WAIT: &str = "__aexit__";

pub(crate) const LENDERS: [&str; 2] = ["contextmanager", "asynccontextmanager"];

pub fn is_exit(name: &str) -> bool {
    matches!(name, EXIT | EXIT_WAIT)
}

fn leaves(body: &[Stmt]) -> bool {
    let mut found = false;
    each_stmt(body, &mut |one| {
        found |= matches!(one.kind, StmtKind::Return(_) | StmtKind::Break | StmtKind::Continue);
    });
    found
}

impl World<'_> {
    pub fn may_swallow(&self, unit: usize, manager: ExprId) -> bool {
        self.swallows(unit, manager, &mut Vec::new())
    }

    fn swallows(&self, unit: usize, manager: ExprId, seen: &mut Vec<(usize, usize)>) -> bool {
        let exprs = &self.units[unit].module.exprs;
        let ExprKind::Call(call) = &exprs[manager].kind else { return true };
        match exprs[call.callee].name().and_then(|name| self.bound(unit, name)) {
            Some((home, Bound::Function(at))) if seen.contains(&(home, at)) => false,
            Some((home, Bound::Function(at))) => {
                seen.push((home, at));
                self.function_swallows(home, self.units[home].found.functions[at].0, seen)
            }
            Some((home, Bound::Class(at))) => self.exit_swallows(home, self.units[home].found.classes[at].0),
            _ => true,
        }
    }

    fn function_swallows(&self, unit: usize, decl: &Function, seen: &mut Vec<(usize, usize)>) -> bool {
        let exprs = &self.units[unit].module.exprs;
        if LENDERS.iter().any(|word| has(exprs, &decl.decorators, word)) {
            return self.body_swallows(unit, &decl.body, seen);
        }
        let result = decl.result.and_then(|id| exprs[id].name()).and_then(|name| self.bound(unit, name));
        match result {
            Some((home, Bound::Class(at))) => self.exit_swallows(home, self.units[home].found.classes[at].0),
            _ => true,
        }
    }

    fn exit_swallows(&self, unit: usize, class: &types::syntax::Class) -> bool {
        let exprs = &self.units[unit].module.exprs;
        let exit = class.body.iter().find_map(|stmt| match &stmt.kind {
            StmtKind::Function(decl) if is_exit(&decl.name) => Some(decl),
            _ => None,
        });
        let is_none = |id: ExprId| matches!(exprs[id].kind, ExprKind::Literal(Literal::None));
        !exit.and_then(|decl| decl.result).is_some_and(is_none)
    }

    fn body_swallows(&self, unit: usize, body: &[Stmt], seen: &mut Vec<(usize, usize)>) -> bool {
        let exprs = &self.units[unit].module.exprs;
        let mut found = false;
        each_stmt(body, &mut |stmt| {
            found |= match &stmt.kind {
                StmtKind::Try(tried) if has_yield(exprs, &tried.body) => {
                    let handled = |body: &[Stmt]| leaves(body) || falls_off(exprs, body);
                    leaves(&tried.last) || tried.handlers.iter().any(|handler| handled(&handler.body))
                }
                StmtKind::With { items, body, .. } if has_yield(exprs, body) => {
                    items.iter().any(|(of, _)| self.swallows(unit, *of, seen))
                }
                _ => false,
            };
        });
        found
    }
}
