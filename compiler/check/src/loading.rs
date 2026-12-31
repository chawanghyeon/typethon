use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{Code, Diagnostic, Fix, Span};
use types::syntax::{self as ast, ExprId, ExprKind as Ast, Name, StmtKind as Written};

use crate::flow::inner;
use crate::world::World;

type Given = BTreeMap<Name, Option<usize>>;

fn future(names: &[ast::ImportName]) -> bool {
    names.iter().any(|one| &*one.name == "annotations")
}

fn written(stmt: &ast::Stmt) -> Vec<ExprId> {
    match &stmt.kind {
        Written::Function(function) => {
            let params = function.params.iter().filter_map(|param| param.annotation);
            params.chain(function.result).collect()
        }
        Written::Annotated { annotation, .. } => vec![*annotation],
        _ => Vec::new(),
    }
}

struct Loading<'w, 'a> {
    world: &'w World<'a>,
    exprs: &'a ast::Exprs,
    given: Given,
}

impl Loading<'_, '_> {
    fn names(&self, stmt: &ast::Stmt) -> Vec<(Name, Option<usize>)> {
        let named = |id: &ExprId| match &self.exprs[*id].kind {
            Ast::Name(name) => Some((name.clone(), None)),
            _ => None,
        };
        match &stmt.kind {
            Written::Function(function) => {
                vec![(function.name.clone(), Some(self.world.input.sources.line(stmt.span)))]
            }
            Written::Class(class) => vec![(class.name.clone(), None)],
            Written::Alias { name, .. } => vec![(name.clone(), None)],
            Written::Assign(targets, _) => targets.iter().filter_map(named).collect(),
            Written::Annotated { target, value: Some(_), .. } => named(target).into_iter().collect(),
            Written::Import(import) => {
                let bound = |one: &ast::ImportName| one.bound.clone().unwrap_or(one.name.clone());
                import.names.iter().map(|one| (bound(one), None)).collect()
            }
            _ => Vec::new(),
        }
    }

    fn coming(&self, body: &[ast::Stmt]) -> BTreeSet<Name> {
        body.iter().flat_map(|stmt| self.names(stmt)).map(|(name, _)| name).collect()
    }

    fn misread(&self, stmt: &ast::Stmt, own: &Given, coming: &BTreeSet<Name>) -> Option<Diagnostic> {
        if let Written::Class(class) = &stmt.kind {
            let mut inside = Given::new();
            let mut held = coming.clone();
            held.extend(self.coming(&class.body));
            for item in &class.body {
                if let Some(found) = self.misread(item, &inside, &held) {
                    return Some(found);
                }
                inside.extend(self.names(item));
            }
        }
        written(stmt).into_iter().find_map(|id| self.unready(id, false, (own, coming)))
    }

    fn is_quoted(&self, span: Span) -> bool {
        let before = Span { start: span.start.saturating_sub(1), end: span.start, ..span };
        matches!(self.world.input.sources.text(before), "\"" | "'")
    }

    fn unready(&self, id: ExprId, is_used: bool, names: (&Given, &BTreeSet<Name>)) -> Option<Diagnostic> {
        let expr = &self.exprs[id];
        if self.is_quoted(expr.span) {
            return None;
        }
        if let Ast::Name(name) = &expr.kind {
            let state = match names.0.get(name).or_else(|| self.given.get(name)) {
                None if names.1.contains(name) => "is not defined yet".to_owned(),
                Some(Some(line)) if is_used => format!("is the function of line {line}"),
                _ => return None,
            };
            let text = format!("`{name}` {state} where CPython evaluates this annotation");
            let line = "from __future__ import annotations";
            let edits = self.world.import_edit(0, line).into_iter().collect();
            let fix = Fix::safe(format!("add `{line}`, so CPython does not evaluate annotations"), edits);
            return Some(Diagnostic::new(Code::ForwardReference, expr.span, text).with(fix));
        }
        let used = match &expr.kind {
            Ast::Binary(_, left, right) => vec![*left, *right],
            Ast::Subscript(of, _) | Ast::Attribute(of, _) => vec![*of],
            _ => Vec::new(),
        };
        inner(self.exprs, id).into_iter().find_map(|part| self.unready(part, used.contains(&part), names))
    }
}

impl World<'_> {
    pub(crate) fn annotations_ready(&mut self) {
        let module = self.units[0].module;
        let is_later = |stmt: &ast::Stmt| match &stmt.kind {
            Written::Import(import) => import.from.as_deref() == Some("__future__") && future(&import.names),
            _ => false,
        };
        if module.body.iter().any(is_later) {
            return;
        }
        let mut loading = Loading { world: self, exprs: &module.exprs, given: Given::new() };
        let mut coming = loading.coming(&module.body);
        coming.retain(|name| !crate::bases::is_builtin(name));
        let mut found = Vec::new();
        for stmt in &module.body {
            found.extend(loading.misread(stmt, &Given::new(), &coming));
            let names = loading.names(stmt);
            loading.given.extend(names);
        }
        self.errors.extend(found);
    }
}
