use std::collections::BTreeMap;

use crate::Reader;
use crate::tree::{Class, ExprId, ExprKind, Literal, Name, Stmt, StmtKind};

impl Reader<'_> {
    pub(crate) fn docs_read(&mut self, body: &[Stmt]) {
        let told: BTreeMap<Name, Option<Literal>> =
            body.iter().filter_map(|stmt| self.told_by(stmt)).collect();
        for id in self.exprs.since(0) {
            let ExprKind::Attribute(of, name) = &self.exprs[id].kind else { continue };
            let known = self.exprs[*of].name().filter(|_| &**name == "__doc__").and_then(|of| told.get(of));
            if let Some(text) = known.cloned() {
                self.exprs.swap(id, ExprKind::Literal(text.unwrap_or(Literal::None)));
            }
        }
    }

    fn told_by(&self, stmt: &Stmt) -> Option<(Name, Option<Literal>)> {
        let (name, body) = match &stmt.kind {
            StmtKind::Function(made) => (&made.name, &made.body),
            StmtKind::Class(class) => (&class.name, &class.body),
            _ => return None,
        };
        let text = body.first().and_then(|first| match &first.kind {
            StmtKind::Expr(id) => self.one_line(*id),
            _ => None,
        });
        match &stmt.kind {
            StmtKind::Class(class) if text.is_none() => self.doc_made(class).map(|made| (name.clone(), made)),
            _ => Some((name.clone(), text)),
        }
    }

    fn one_line(&self, id: ExprId) -> Option<Literal> {
        match &self.exprs[id].kind {
            ExprKind::Literal(text @ Literal::Str(line)) if !line.contains('\n') => Some(text.clone()),
            _ => None,
        }
    }

    fn doc_made(&self, class: &Class) -> Option<Option<Literal>> {
        let is_record =
            class.bases.iter().any(|id| self.exprs[*id].name().is_some_and(|name| &**name == "NamedTuple"));
        if !is_record {
            return (class.bases.is_empty() && class.decorators.is_empty()).then_some(None);
        }
        let fields = class.body.iter().filter_map(|stmt| match &stmt.kind {
            StmtKind::Annotated { target, .. } => self.exprs[*target].name().map(|name| name.to_string()),
            _ => None,
        });
        let fields: Vec<String> = fields.collect();
        Some(Some(Literal::Str(format!("{}({})", class.own_name(), fields.join(", ")).into())))
    }
}
