use std::collections::BTreeSet;

use diagnostics::Span;

use crate::Reader;
use crate::tree::{Call, ExprId, ExprKind, Exprs, Function, Name, Stmt, StmtKind};

pub fn decorator_name(exprs: &Exprs, decorator: ExprId) -> Option<&Name> {
    match &exprs[decorator].kind {
        ExprKind::Name(name) => Some(name),
        ExprKind::Call(call) => decorator_name(exprs, call.callee),
        _ => None,
    }
}

impl Reader<'_> {
    pub(crate) fn functions_decorated(&mut self, body: Vec<Stmt>) -> Vec<Stmt> {
        let named = |stmt: &Stmt| match &stmt.kind {
            StmtKind::Function(one) => Some(one.name.clone()),
            _ => None,
        };
        let own: BTreeSet<Name> = body.iter().filter_map(named).collect();
        let mut out = Vec::new();
        for mut stmt in body {
            let applied = match &mut stmt.kind {
                StmtKind::Function(one) if self.is_decorated(one, &own) => Some(self.applied(one)),
                _ => None,
            };
            out.push(stmt);
            out.extend(applied);
        }
        out
    }

    fn is_decorated(&self, one: &Function, own: &BTreeSet<Name>) -> bool {
        let is_own = |id: &ExprId| decorator_name(&self.exprs, *id).is_some_and(|name| own.contains(name));
        !one.decorators.is_empty() && one.decorators.iter().all(is_own)
    }

    fn applied(&mut self, one: &mut Function) -> Stmt {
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
