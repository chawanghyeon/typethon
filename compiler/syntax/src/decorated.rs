use std::collections::BTreeSet;

use diagnostics::Span;

use crate::tree::{Call, ExprId, ExprKind, Exprs, Function, Name, Stmt, StmtKind};

pub fn decorator_name(exprs: &Exprs, decorator: ExprId) -> Option<&Name> {
    match &exprs[decorator].kind {
        ExprKind::Name(name) => Some(name),
        ExprKind::Call(call) => decorator_name(exprs, call.callee),
        _ => None,
    }
}

pub fn root_name(exprs: &Exprs, id: ExprId) -> Option<&Name> {
    match &exprs[id].kind {
        ExprKind::Name(name) => Some(name),
        ExprKind::Call(call) => root_name(exprs, call.callee),
        ExprKind::Attribute(of, _) | ExprKind::Subscript(of, _) => root_name(exprs, *of),
        _ => None,
    }
}

pub(crate) struct Decorated<'e> {
    exprs: &'e mut Exprs,
    own: BTreeSet<Name>,
    outside: BTreeSet<Name>,
}

impl<'e> Decorated<'e> {
    pub(crate) fn new(exprs: &'e mut Exprs) -> Self {
        Self { exprs, own: BTreeSet::new(), outside: BTreeSet::new() }
    }

    pub(crate) fn applied(&mut self, body: Vec<Stmt>) -> Vec<Stmt> {
        let named = |stmt: &Stmt| match &stmt.kind {
            StmtKind::Function(one) => Some(one.name.clone()),
            _ => None,
        };
        self.own = body.iter().filter_map(named).collect();
        let mut out = Vec::new();
        for mut stmt in body {
            let made = match &mut stmt.kind {
                StmtKind::Function(one) if self.is_decorated(one) => Some(self.apply(one)),
                _ => None,
            };
            out.push(stmt);
            out.extend(made);
            if let Some(StmtKind::Assign(targets, value)) = out.last().map(|last| &last.kind)
                && let [target] = targets[..]
                && self.is_outside(*value)
            {
                self.outside.extend(self.exprs[target].name().cloned());
            }
        }
        out
    }

    fn is_outside(&self, id: ExprId) -> bool {
        matches!(self.exprs[id].kind, ExprKind::Package(_))
            || root_name(self.exprs, id).is_some_and(|name| self.outside.contains(name))
    }

    fn is_decorated(&self, one: &Function) -> bool {
        let is_known = |id: &ExprId| {
            decorator_name(self.exprs, *id).is_some_and(|name| self.own.contains(name))
                || self.is_outside(*id)
        };
        !one.decorators.is_empty() && one.decorators.iter().all(is_known)
    }

    fn apply(&mut self, one: &mut Function) -> Stmt {
        let decorators = std::mem::take(&mut one.decorators);
        let hidden = Name::from(format!("{}$", one.name));
        let name = std::mem::replace(&mut one.name, hidden.clone());
        let first = self.exprs[decorators[0]].span;
        let mut value = self.exprs.add(ExprKind::Name(hidden), first);
        for callee in decorators.into_iter().rev() {
            let call = Call { callee, args: vec![value], keywords: Vec::new() };
            value = self.exprs.add(ExprKind::Call(call), self.exprs[callee].span);
        }
        let span: Span = first;
        let target = self.exprs.add(ExprKind::Name(name), span);
        Stmt { kind: StmtKind::Assign(vec![target], value), span }
    }
}
