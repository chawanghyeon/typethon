use resolve::Bound;
use std::collections::{BTreeMap, BTreeSet};
use types::syntax::diagnostics::{Code, Diagnostic, Fix, Span};
use types::syntax::{self as ast, ExprId, ExprKind as Ast, Name, StmtKind as Written};

use crate::read::flow::inner;
use crate::world::{PROGRAM, World};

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
                vec![(function.name.clone(), Some(self.world.input.sources.place(stmt.span).1))]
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

    fn is_builtin(&self, name: &str) -> bool {
        crate::name::builtins::builtin(name).is_some() || self.world.library_class(name).is_some()
    }

    fn is_inner_later(&self, name: &Name, used: Span) -> bool {
        let is_bare = name.contains('.') && !self.world.input.sources.text(used).contains('.');
        let found = &self.world.units[PROGRAM].found;
        is_bare && found.classes.iter().any(|(class, span)| class.name == *name && span.start > used.start)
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
                _ if self.is_inner_later(name, expr.span) => "is not defined yet".to_owned(),
                None if names.1.contains(name) && !self.is_builtin(name) => "is not defined yet".to_owned(),
                Some(Some(line)) if is_used => format!("is the function of line {line}"),
                _ => return None,
            };
            let shown = self.world.text(0, id);
            let text = format!("`{shown}` {state} where CPython evaluates this annotation");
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

impl Loading<'_, '_> {
    fn unready_alias(&self, stmt: &ast::Stmt, coming: &BTreeSet<Name>) -> Option<Diagnostic> {
        let Written::Assign(targets, value) = &stmt.kind else {
            return None;
        };
        let name = self.exprs[*targets.first()?].name()?;
        if !matches!(self.world.units[PROGRAM].found.bound(name), Some(Bound::Alias(_))) {
            return None;
        }
        let (later, id) = self.later(*value, coming)?;
        let text = format!("`{later}` is defined below `{name}`, which CPython builds when the module loads");
        let fix = Fix::help(format!("define `{later}` above `{name}`"));
        Some(Diagnostic::new(Code::ForwardReference, self.exprs[id].span, text).with(fix))
    }

    fn later(&self, id: ExprId, coming: &BTreeSet<Name>) -> Option<(Name, ExprId)> {
        match &self.exprs[id].kind {
            Ast::Name(name) => {
                let is_read = !self.is_quoted(self.exprs[id].span) && coming.contains(name);
                (is_read && !self.given.contains_key(name)).then(|| (name.clone(), id))
            }
            Ast::Lambda(_) => None,
            _ => inner(self.exprs, id).into_iter().find_map(|part| self.later(part, coming)),
        }
    }

    fn unready_default(&self, stmt: &ast::Stmt, coming: &BTreeSet<Name>) -> Option<Diagnostic> {
        match &stmt.kind {
            Written::Function(function) => {
                let found = &self.world.units[PROGRAM].found;
                let is_plain =
                    |name: &Name| found.value(name).is_some_and(|at| found.values[at].start.is_some());
                let coming: BTreeSet<Name> = coming.iter().filter(|name| !is_plain(name)).cloned().collect();
                let own = &function.name;
                let whole = |id: ExprId| match &self.exprs[id].kind {
                    Ast::Name(name) if name.starts_with('$') => {
                        found.value(name).map_or(id, |at| found.values[at].written)
                    }
                    _ => id,
                };
                let defaults = function.params.iter().filter_map(|param| param.default).map(whole);
                defaults.filter_map(|id| Some((id, self.later(id, &coming)?))).map(|(id, (name, _))| {
                    let shown = self.world.text(0, id);
                    let is_enum = matches!(self.exprs[id].kind, Ast::Attribute(..));
                    let (text, help) = if is_enum {
                        let text = format!("CPython reads `{shown}` here before the enum `{name}` is defined");
                        (text, format!("define `{name}` above it"))
                    } else {
                        let text = format!(
                            "`{name}` is defined below `{own}`, but CPython builds `{own}` when the module loads"
                        );
                        (text, format!("define `{name}` above `{own}`"))
                    };
                    Diagnostic::new(Code::ForwardReference, self.exprs[id].span, text).with(Fix::help(help))
                }).next()
            }
            Written::Class(class) => {
                let held: BTreeSet<Name> = coming.difference(&self.coming(&class.body)).cloned().collect();
                class.body.iter().find_map(|item| match &item.kind {
                    Written::Function(_) => self.unready_default(item, &held),
                    Written::Annotated { value: Some(value), .. } => {
                        let (_, id) = self.later(*value, &held)?;
                        let text = crate::func::signatures::DEFAULT;
                        Some(Diagnostic::new(Code::InvalidConstant, self.exprs[id].span, text))
                    }
                    _ => None,
                })
            }
            _ => None,
        }
    }
}

type Told<'t> = &'t dyn Fn(&Loading, &ast::Stmt, &BTreeSet<Name>) -> Option<Diagnostic>;

impl World<'_> {
    fn loaded(&mut self, told: Told) {
        let module = self.units[PROGRAM].module;
        let mut loading = Loading { world: self, exprs: &module.exprs, given: Given::new() };
        let mut coming = loading.coming(&module.body);
        coming.retain(|name| !crate::class::bases::is_builtin(name));
        let mut found = Vec::new();
        for stmt in &module.body {
            found.extend(told(&loading, stmt, &coming));
            let names = loading.names(stmt);
            loading.given.extend(names);
        }
        self.errors.extend(found);
    }

    pub(crate) fn defaults_ready(&mut self) {
        self.loaded(&|loading, stmt, coming| {
            loading.unready_default(stmt, coming).or_else(|| loading.unready_alias(stmt, coming))
        });
    }

    pub(crate) fn annotations_ready(&mut self) {
        let module = self.units[PROGRAM].module;
        let is_later = |stmt: &ast::Stmt| match &stmt.kind {
            Written::Import(import) => import.from.as_deref() == Some("__future__") && future(&import.names),
            _ => false,
        };
        if module.body.iter().any(is_later) {
            return;
        }
        self.loaded(&|loading, stmt, coming| loading.misread(stmt, &Given::new(), coming));
    }
}
