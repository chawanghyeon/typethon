use std::collections::BTreeSet;

use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{self as ast, Binary, ExprId, ExprKind, Exprs, Name, Stmt, StmtKind};

use crate::flow::{each_expr, each_stmt, inner, parts, walk};
use crate::funcs::has;
use crate::given::stored_here;
use crate::world::{PROGRAM, World};

const MISSING: [&str; 3] = ["AttributeError", "Exception", "BaseException"];

struct Start<'a> {
    at: usize,
    class: &'a ast::Class,
    exprs: &'a Exprs,
    init: &'a ast::Function,
    own: &'a Name,
}

struct Later<'a> {
    stmt: &'a Stmt,
    target: ExprId,
    value: ExprId,
    name: &'a Name,
}

pub(crate) fn is_docstring(exprs: &Exprs, stmt: &Stmt) -> bool {
    match &stmt.kind {
        StmtKind::Expr(id) => matches!(exprs[*id].kind, ExprKind::Literal(ast::Literal::Str(_))),
        _ => false,
    }
}

pub(crate) fn is_named(exprs: &Exprs, id: ExprId, name: &str) -> bool {
    exprs[id].name().is_some_and(|one| **one == *name)
}

fn is_class_of(exprs: &Exprs, id: ExprId) -> bool {
    matches!(&exprs[id].kind, ExprKind::Call(call) if is_named(exprs, call.callee, "type"))
}

pub(crate) fn part_of<'a>(exprs: &'a Exprs, id: ExprId, own: &str) -> Option<&'a Name> {
    match &exprs[id].kind {
        ExprKind::Attribute(of, name) if is_named(exprs, *of, own) => Some(name),
        _ => None,
    }
}

fn targets(stmt: &Stmt) -> Vec<ExprId> {
    match &stmt.kind {
        StmtKind::Assign(all, _) => all.clone(),
        StmtKind::Annotated { target, .. } | StmtKind::Augmented(target, ..) => vec![*target],
        StmtKind::For { target, .. } => vec![*target],
        StmtKind::With { items, .. } => items.iter().filter_map(|(_, into)| *into).collect(),
        _ => Vec::new(),
    }
}

fn stores_in<'a>(exprs: &'a Exprs, id: ExprId, found: &mut Vec<(ExprId, &'a Name)>) {
    match &exprs[id].kind {
        ExprKind::Tuple(all) | ExprKind::List(all) => {
            all.iter().for_each(|one| stores_in(exprs, *one, found))
        }
        ExprKind::Star(of) => stores_in(exprs, *of, found),
        ExprKind::Attribute(_, name) => found.push((id, name)),
        _ => {}
    }
}

pub(crate) fn stores<'a>(exprs: &'a Exprs, body: &[Stmt]) -> Vec<(ExprId, &'a Name)> {
    let mut found = Vec::new();
    each_stmt(body, &mut |stmt| {
        targets(stmt).into_iter().for_each(|id| stores_in(exprs, id, &mut found));
        match &stmt.kind {
            StmtKind::Function(inside) => found.extend(stores(exprs, &inside.body)),
            StmtKind::Class(inside) => found.extend(stores(exprs, &inside.body)),
            _ => {}
        }
    });
    found
}

fn may_raise(exprs: &Exprs, id: ExprId) -> bool {
    let mut found = false;
    walk(exprs, id, &mut |one| {
        found |= match &exprs[one].kind {
            ExprKind::Call(_) | ExprKind::Await(_) | ExprKind::Subscript(..) => true,
            ExprKind::Binary(how, ..) => matches!(
                how,
                Binary::Div
                    | Binary::FloorDiv
                    | Binary::Mod
                    | Binary::Pow
                    | Binary::LeftShift
                    | Binary::RightShift
            ),
            _ => false,
        };
    });
    found
}

fn takes_none(exprs: &Exprs, id: ExprId) -> bool {
    match &exprs[id].kind {
        ExprKind::Literal(ast::Literal::None) => true,
        ExprKind::Binary(Binary::BitOr, left, right) => takes_none(exprs, *left) || takes_none(exprs, *right),
        ExprKind::Subscript(of, _) => is_named(exprs, *of, "Optional"),
        _ => false,
    }
}

impl<'a> Start<'a> {
    fn methods(&self, world: &World<'a>) -> BTreeSet<&'a Name> {
        let mut found = BTreeSet::new();
        for home in world.lineage(self.at) {
            let home = &world.class_decls[home];
            let exprs = &world.units[home.unit].module.exprs;
            for stmt in &home.decl.body {
                if let StmtKind::Function(one) = &stmt.kind
                    && *one.name != *"__init__"
                    && !["staticmethod", "classmethod"].iter().any(|how| has(exprs, &one.decorators, how))
                {
                    found.insert(&one.name);
                }
            }
        }
        found
    }

    fn whole_in(&self, methods: &BTreeSet<&'a Name>, id: ExprId, found: &mut Vec<Option<&'a Name>>) {
        if is_named(self.exprs, id, self.own) {
            found.push(None);
        }
        if let Some(name) = part_of(self.exprs, id, self.own) {
            return found.extend(methods.get(name).map(|name| Some(*name)));
        }
        if !is_class_of(self.exprs, id) {
            let skipped = self.named_base(id);
            inner(self.exprs, id)
                .into_iter()
                .filter(|one| Some(*one) != skipped)
                .for_each(|one| self.whole_in(methods, one, found));
        }
    }

    fn named_base(&self, id: ExprId) -> Option<ExprId> {
        let ExprKind::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        let is_start = match &self.exprs[call.callee].kind {
            ExprKind::Attribute(of, name) => **name == *"__init__" && self.exprs[*of].name().is_some(),
            _ => false,
        };
        call.args.first().copied().filter(|_| is_start)
    }

    fn whole_uses(&self, methods: &BTreeSet<&'a Name>, stmt: &Stmt) -> Vec<Option<&'a Name>> {
        let mut found = Vec::new();
        each_stmt(std::slice::from_ref(stmt), &mut |one| {
            parts(one).into_iter().for_each(|id| self.whole_in(methods, id, &mut found));
            if let StmtKind::Function(inside) = &one.kind
                && inside.params.iter().all(|param| param.name != *self.own)
            {
                found.extend(inside.body.iter().flat_map(|stmt| self.whole_uses(methods, stmt)));
            }
        });
        found
    }

    fn own_stores(&self, body: &[Stmt]) -> Vec<(ExprId, &'a Name)> {
        let mut found = stores(self.exprs, body);
        found.retain(|(id, _)| part_of(self.exprs, *id, self.own).is_some());
        found
    }

    fn later(&self, stmt: &'a Stmt, late: &BTreeSet<&Name>) -> Option<Later<'a>> {
        let (target, value) = match &stmt.kind {
            StmtKind::Assign(all, value) => (*all.first().filter(|_| all.len() == 1)?, *value),
            StmtKind::Annotated { target, value, .. } => (*target, (*value)?),
            _ => return None,
        };
        let name = part_of(self.exprs, target, self.own).filter(|name| late.contains(name))?;
        Some(Later { stmt, target, value, name })
    }

    fn is_base_start(&self, stmt: &Stmt) -> bool {
        let StmtKind::Expr(id) = &stmt.kind else {
            return false;
        };
        let called = |id: ExprId| match &self.exprs[id].kind {
            ExprKind::Call(call) => Some(call.callee),
            _ => None,
        };
        match called(*id).map(|callee| &self.exprs[callee].kind) {
            Some(ExprKind::Attribute(of, name)) => {
                **name == *"__init__" && called(*of).is_some_and(|one| is_named(self.exprs, one, "super"))
            }
            _ => false,
        }
    }
}

fn mentions(exprs: &Exprs, id: ExprId, is_it: impl Fn(&Name) -> bool) -> bool {
    let mut found = false;
    walk(exprs, id, &mut |one| found |= exprs[one].name().is_some_and(&is_it));
    found
}

impl<'a> World<'a> {
    pub(crate) fn told_unset(&mut self) {
        let classes: Vec<(usize, &'a ast::Class)> = self
            .class_decls
            .iter()
            .enumerate()
            .filter(|(_, one)| one.in_program())
            .map(|(at, one)| (at, one.decl))
            .collect();
        let exprs: &'a Exprs = &self.units[PROGRAM].module.exprs;
        for (at, class) in classes {
            let mut inits = class.body.iter().filter_map(|stmt| match &stmt.kind {
                StmtKind::Function(one) if *one.name == *"__init__" => Some(one),
                _ => None,
            });
            let Some((init, own)) =
                inits.next_back().and_then(|init| Some((init, &init.params.first()?.name)))
            else {
                continue;
            };
            let start = Start { at, class, exprs, init, own };
            let late = self.used_early(&start);
            let found: Vec<Diagnostic> = late.into_iter().chain(self.never_set(&start)).collect();
            if found.is_empty() {
                continue;
            }
            self.errors.extend(found);
            let is_it = |decl: &ast::Function| std::ptr::eq(decl, init);
            self.funcs.iter_mut().filter(|func| func.decl.is_some_and(is_it)).for_each(|func| {
                func.is_broken = true;
            });
        }
    }

    fn used_early(&self, start: &Start<'a>) -> Option<Diagnostic> {
        if !start.class.decorators.is_empty() {
            return None;
        }
        let body = start.init.body.as_slice();
        let methods = start.methods(self);
        let at = body.iter().position(|stmt| !start.whole_uses(&methods, stmt).is_empty())?;
        let (stmt, early) = (&body[at], start.own_stores(&body[..at]));
        if start.is_base_start(stmt) && self.is_error_class(start.at) {
            let text = "an exception keeps the arguments of `super().__init__` in `args`, so it cannot be one of them";
            let help = Fix::help("leave the object out of the arguments");
            return Some(Diagnostic::new(Code::UnboundVariable, stmt.span, text).with(help));
        }
        let early: BTreeSet<&Name> = early.into_iter().map(|(_, name)| name).collect();
        let is_late = |name: &&'a Name| !early.contains(name) && !methods.contains(name);
        let late: BTreeSet<&Name> =
            start.own_stores(&body[at..]).into_iter().map(|(_, name)| name).filter(is_late).collect();
        let first = late.first()?;
        let text = format!(
            "field `self.{first}` is first assigned after this statement, which uses the whole object"
        );
        let uses = start.whole_uses(&methods, stmt);
        let fix = self.fields_first(start, &body[at..], &late).unwrap_or_else(|| {
            let used: BTreeSet<&Name> = uses.into_iter().flatten().collect();
            let before = format!("assign `self.{first}` before it");
            Fix::help(match used.first() {
                Some(name) if is_plain(start.class, name) => format!(
                    "{before}, with an empty value where there is none yet, or make `{name}` a `@staticmethod` that takes the fields it reads"
                ),
                Some(_) => before,
                None => format!("{before}, or hand over the fields that are needed in place of the whole object"),
            })
        });
        Some(Diagnostic::new(Code::UnboundVariable, stmt.span, text).with(fix))
    }

    fn fields_first(&self, start: &Start<'a>, rest: &'a [Stmt], late: &BTreeSet<&Name>) -> Option<Fix> {
        let (exprs, sources) = (start.exprs, self.input.sources);
        let found: Vec<Later> = rest[1..].iter().filter_map(|stmt| start.later(stmt, late)).collect();
        let names: BTreeSet<&Name> = found.iter().map(|one| one.name).collect();
        let mut bound: BTreeSet<Name> = BTreeSet::from([start.own.clone()]);
        each_stmt(rest, &mut |stmt| bound.extend(stored_here(exprs, stmt)));
        let is_alone = |stmt: &Stmt| sources.indent(stmt.span).is_some();
        let is_ready = |one: &Later| {
            is_alone(one.stmt)
                && !mentions(exprs, one.value, |name| bound.contains(name))
                && !self.changes_before(exprs, rest, (one, &found))
        };
        let is_whole = names == *late && found.len() == late.len();
        if !is_whole || !is_alone(&rest[0]) || !found.iter().all(is_ready) {
            return None;
        }
        let moved = found.iter().map(|one| sources.text(sources.whole_lines(one.stmt.span))).collect();
        let first = Edit { span: sources.whole_lines(rest[0].span).at_start(), text: moved };
        let left = found.iter().filter_map(|one| self.left_behind(start, one));
        let edits = std::iter::once(first).chain(left).collect();
        let early: Vec<String> = found
            .iter()
            .filter(|one| may_raise(exprs, one.value))
            .map(|one| format!("`{}`", sources.text(exprs[one.value].span)))
            .collect();
        let shown: Vec<String> = found.iter().map(|one| format!("`self.{}`", one.name)).collect();
        let title = format!("assign {} before it", shown.join(", "));
        if early.is_empty() {
            return Some(Fix::safe(title, edits));
        }
        let title = format!("{title}; this runs, and may raise, first: {}", early.join(", "));
        Some(Fix::unsafe_one(title, edits))
    }

    fn changes_before(&self, exprs: &Exprs, rest: &[Stmt], (one, found): (&Later, &[Later])) -> bool {
        let is_moved = |stmt: &Stmt| found.iter().any(|one| one.stmt.span == stmt.span);
        let between = rest.iter().take_while(|stmt| stmt.span != one.stmt.span);
        let mut steps = Vec::new();
        for stmt in between.filter(|stmt| !is_moved(stmt)) {
            each_expr(exprs, std::slice::from_ref(stmt), &mut |id| steps.push(id));
        }
        let calls = steps.iter().any(|id| matches!(exprs[*id].kind, ExprKind::Call(_)));
        self.may_change(exprs, &steps, one.value) || (calls && self.reads_changing(exprs, one.value))
    }

    fn left_behind(&self, start: &Start<'a>, one: &Later) -> Option<Edit> {
        let exprs = start.exprs;
        let count = |body| stores(exprs, body).into_iter().filter(|(_, name)| *name == one.name).count();
        if count(&self.units[PROGRAM].module.body) == count(&start.init.body) {
            let span = self.input.sources.whole_lines(one.stmt.span);
            return Some(Edit { span, text: String::new() });
        }
        let (from, to) = (exprs[one.target].span, exprs[one.value].span);
        let is_told = matches!(one.stmt.kind, StmtKind::Annotated { .. });
        is_told.then(|| Edit { span: Span { start: from.end, end: to.start, ..from }, text: " = ".into() })
    }

    fn reads_changing(&self, exprs: &Exprs, id: ExprId) -> bool {
        let mut changed: BTreeSet<&Name> = BTreeSet::new();
        each_inside(&self.units[PROGRAM].module.body, &mut |stmt| {
            if let StmtKind::Global(names) = &stmt.kind {
                changed.extend(names);
            }
        });
        mentions(exprs, id, |name| changed.contains(name))
    }

    fn never_set(&self, start: &Start<'a>) -> Option<Diagnostic> {
        let exprs = start.exprs;
        let mut set: BTreeSet<&Name> = BTreeSet::new();
        for home in self.lineage(start.at) {
            let home = &self.class_decls[home];
            let exprs = &self.units[home.unit].module.exprs;
            for stmt in &home.decl.body {
                match &stmt.kind {
                    StmtKind::Function(one) if *one.name == *"__init__" => {
                        set.extend(stores(exprs, &one.body).into_iter().map(|(_, name)| name));
                    }
                    StmtKind::Annotated { target, .. } if !std::ptr::eq(home.decl, start.class) => {
                        set.extend(exprs[*target].name());
                    }
                    _ => {}
                }
            }
        }
        let missing: Vec<(&Stmt, &Name, ExprId)> = start
            .class
            .body
            .iter()
            .filter_map(|stmt| match &stmt.kind {
                StmtKind::Annotated { target, annotation, value: None } => {
                    Some((stmt, exprs[*target].name()?, *annotation))
                }
                _ => None,
            })
            .filter(|(_, name, _)| !set.contains(name))
            .collect();
        let (stmt, name, _) = missing.first()?;
        let first = start.init.body.iter().find(|stmt| !is_docstring(exprs, stmt));
        let first = first.filter(|one| !matches!(one.kind, StmtKind::Function(_) | StmtKind::Pass));
        let indent = first.and_then(|one| self.input.sources.indent(one.span));
        let is_empty = missing.iter().all(|(_, name, of)| takes_none(exprs, *of) && !self.is_asked(name));
        let fix = match first.zip(indent).filter(|_| is_empty) {
            Some((one, indent)) => {
                let lines =
                    missing.iter().map(|(_, name, _)| format!("{}.{name} = None\n{indent}", start.own));
                let told = format!(
                    "start it empty: `{}.{name} = None`; CPython has no field until one is assigned",
                    start.own
                );
                Fix::unsafe_one(told, vec![Edit { span: one.span.at_start(), text: lines.collect() }])
            }
            None => Fix::help(format!("assign `self.{name}` in `__init__`")),
        };
        let text = format!("field `self.{name}` is not assigned in `__init__`");
        Some(Diagnostic::new(Code::UnboundVariable, stmt.span, text).with(fix))
    }

    fn is_asked(&self, field: &Name) -> bool {
        let module = self.units[PROGRAM].module;
        let mut found = false;
        let mut look = |stmt: &Stmt| {
            if let StmtKind::Try(tried) = &stmt.kind {
                let mut caught = tried.handlers.iter().map(|one| one.class);
                let is_wide = |id| MISSING.iter().any(|name| is_named(&module.exprs, id, name));
                let is_missing = caught.any(|class| class.is_none_or(is_wide));
                each_expr(&module.exprs, &tried.body, &mut |id| {
                    let is_it =
                        matches!(&module.exprs[id].kind, ExprKind::Attribute(_, name) if name == field);
                    found |= is_missing && is_it;
                });
            }
        };
        each_inside(&module.body, &mut look);
        found
    }
}

pub(crate) fn each_inside<'a>(body: &'a [Stmt], visit: &mut dyn FnMut(&'a Stmt)) {
    for stmt in body {
        visit(stmt);
        match &stmt.kind {
            StmtKind::Function(one) => each_inside(&one.body, visit),
            StmtKind::Class(one) => each_inside(&one.body, visit),
            _ => stmt.blocks().into_iter().for_each(|block| each_inside(block, visit)),
        }
    }
}

fn is_plain(class: &ast::Class, name: &str) -> bool {
    class.body.iter().all(|stmt| match &stmt.kind {
        StmtKind::Function(one) => *one.name != *name || one.decorators.is_empty(),
        _ => true,
    })
}
