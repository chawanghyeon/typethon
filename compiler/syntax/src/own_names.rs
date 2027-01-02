use std::collections::BTreeSet;

use crate::tree::{Compare, ExprId, ExprKind, Literal, Module, Name, StmtKind};

const NAME: &str = "__name__";

impl Module {
    fn guarded(&self) -> BTreeSet<ExprId> {
        let tests = self.body.iter().filter_map(|stmt| match &stmt.kind {
            StmtKind::If { test, .. } => Some(*test),
            _ => None,
        });
        let sides = tests.filter_map(|test| match &self.exprs[test].kind {
            ExprKind::Compare(left, rest) => Some((*left, rest)),
            _ => None,
        });
        let all = |(left, rest): (ExprId, &Vec<(Compare, ExprId)>)| {
            [left].into_iter().chain(rest.iter().map(|(_, right)| *right)).collect::<Vec<_>>()
        };
        sides.flat_map(all).collect()
    }

    pub fn told_names(&mut self, known: &[(&str, Name)]) {
        let guarded = self.guarded();
        for id in self.exprs.since(0) {
            let ExprKind::Name(name) = &self.exprs[id].kind else { continue };
            let told = known.iter().find(|(one, _)| **one == **name);
            if let Some((_, text)) = told.filter(|(one, _)| *one != NAME || !guarded.contains(&id)) {
                self.exprs.swap(id, ExprKind::Literal(Literal::Str(text.clone())));
            }
        }
    }
}
