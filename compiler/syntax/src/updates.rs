use crate::Reader;
use crate::tree::{ExprKind, Function, Literal, Name, Stmt, StmtKind};

const UPDATES: [&str; 13] = [
    "__iadd__",
    "__isub__",
    "__imul__",
    "__imatmul__",
    "__itruediv__",
    "__ifloordiv__",
    "__imod__",
    "__ipow__",
    "__iand__",
    "__ior__",
    "__ixor__",
    "__ilshift__",
    "__irshift__",
];

fn blocks(stmt: &mut Stmt) -> Vec<&mut Vec<Stmt>> {
    match &mut stmt.kind {
        StmtKind::With { body, .. } => vec![body],
        StmtKind::For { inside, .. } | StmtKind::While(_, inside) => {
            vec![&mut inside.body, &mut inside.other]
        }
        StmtKind::If { then, other, .. } => vec![then, other],
        StmtKind::Try(tried) => {
            let mut all = vec![&mut tried.body, &mut tried.other, &mut tried.last];
            all.extend(tried.handlers.iter_mut().map(|handler| &mut handler.body));
            all
        }
        StmtKind::Match(_, cases) => cases.iter_mut().map(|case| &mut case.body).collect(),
        _ => Vec::new(),
    }
}

impl Reader<'_> {
    pub(crate) fn updates(&mut self, made: &mut Function) {
        let own = made.params.first().map(|param| param.name.clone());
        let (Some(own), Some(result)) = (own, made.result) else { return };
        let mut body = made.body.clone();
        if !UPDATES.contains(&&*made.name)
            || !self.ends_with(&body, &own)
            || !self.gives_only(&mut body, &own)
        {
            return;
        }
        let span = self.exprs[result].span;
        made.body = body;
        made.result = Some(self.exprs.add(ExprKind::Literal(Literal::None), span));
    }

    fn ends_with(&self, body: &[Stmt], own: &Name) -> bool {
        match body.last().map(|stmt| &stmt.kind) {
            Some(StmtKind::Return(Some(value))) => {
                matches!(&self.exprs[*value].kind, ExprKind::Name(name) if name == own)
            }
            Some(StmtKind::Raise(..)) => true,
            Some(StmtKind::If { then, other, .. }) => self.ends_with(then, own) && self.ends_with(other, own),
            _ => false,
        }
    }

    fn gives_only(&self, body: &mut [Stmt], own: &Name) -> bool {
        body.iter_mut().all(|stmt| {
            if let StmtKind::Return(value) = &mut stmt.kind {
                let given = value.take();
                return given
                    .is_some_and(|id| matches!(&self.exprs[id].kind, ExprKind::Name(name) if name == own));
            }
            blocks(stmt).into_iter().all(|block| self.gives_only(block, own))
        })
    }
}
