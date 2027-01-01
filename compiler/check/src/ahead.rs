use std::collections::BTreeSet;

use types::syntax::diagnostics::{Edit, Fix, Sources, Span};
use types::syntax::{self as ast, Compare, ExprId, ExprKind, Exprs, Literal, Name, Stmt, StmtKind};

use crate::flow::{each_expr, each_stmt, inner, parts, walk};
use crate::given::{stored, stored_here};
use crate::world::{PROGRAM, World};

const CAUGHT: [&str; 3] = ["AttributeError", "TypeError", "AssertionError"];
const CHECKS: &str = "check `is not None` first: the program stops here when it is None";

#[derive(Clone, Copy)]
pub(crate) struct Step<'a> {
    pub(crate) block: &'a [Stmt],
    pub(crate) at: usize,
    pub(crate) parent: Option<&'a Stmt>,
}

impl<'a> Step<'a> {
    pub(crate) fn stmt(&self) -> &'a Stmt {
        &self.block[self.at]
    }
}

fn held(stmt: &Stmt) -> Vec<&[Stmt]> {
    match &stmt.kind {
        StmtKind::Function(function) => vec![&function.body],
        StmtKind::Class(class) => vec![&class.body],
        _ => stmt.blocks(),
    }
}

pub(crate) fn path_to(body: &[Stmt], place: u32) -> Vec<Step<'_>> {
    let (mut path, mut block, mut parent) = (Vec::new(), body, None);
    while let Some(at) = block.iter().position(|one| one.span.start <= place && place < one.span.end) {
        path.push(Step { block, at, parent });
        parent = Some(&block[at]);
        let next = held(&block[at]).into_iter().find(|inside| {
            let whole = inside.first().zip(inside.last());
            whole.is_some_and(|(first, last)| first.span.start <= place && place < last.span.end)
        });
        let Some(next) = next else {
            break;
        };
        block = next;
    }
    path
}

pub(crate) fn within<'s, 'a>(path: &'s [Step<'a>]) -> &'s [Step<'a>] {
    let is_function =
        |step: &Step| step.parent.is_some_and(|parent| matches!(parent.kind, StmtKind::Function(_)));
    &path[path.iter().rposition(is_function).unwrap_or(0)..]
}

fn always_first(exprs: &Exprs, id: ExprId) -> Vec<ExprId> {
    match &exprs[id].kind {
        ExprKind::And(all) | ExprKind::Or(all) => all.iter().take(1).copied().collect(),
        ExprKind::Compare(left, rest) => {
            std::iter::once(*left).chain(rest.iter().take(1).map(|(_, one)| *one)).collect()
        }
        ExprKind::Choice { test, .. } => vec![*test],
        ExprKind::Many { over, .. } => over.iter().take(1).map(|one| one.items).collect(),
        _ => inner(exprs, id),
    }
}

fn before(exprs: &Exprs, roots: &[ExprId], id: ExprId) -> Option<Vec<ExprId>> {
    let mut first = Vec::new();
    for root in roots {
        if *root == id {
            return Some(first);
        }
        if let Some(more) = before(exprs, &always_first(exprs, *root), id) {
            first.extend(more);
            return Some(first);
        }
        first.push(*root);
    }
    None
}

fn is_dotted(exprs: &Exprs, id: ExprId) -> bool {
    match &exprs[id].kind {
        ExprKind::Name(_) => true,
        ExprKind::Attribute(of, _) => is_dotted(exprs, *of),
        _ => false,
    }
}

fn is_taken_whole(stmt: &Stmt) -> bool {
    match &stmt.kind {
        StmtKind::With { is_async, .. } | StmtKind::For { is_async, .. } => !is_async,
        StmtKind::Assign(..) | StmtKind::Annotated { .. } | StmtKind::Augmented(..) => true,
        StmtKind::Expr(_) | StmtKind::Return(_) | StmtKind::If { .. } | StmtKind::Raise(..) => true,
        _ => false,
    }
}

fn is_none_caught(exprs: &Exprs, path: &[Step]) -> bool {
    let mut found = false;
    let mut look = |id: ExprId| {
        walk(exprs, id, &mut |id| {
            found |= matches!(&exprs[id].kind, ExprKind::Name(name) if CAUGHT.contains(&&**name));
        });
    };
    for step in path {
        match step.parent.map(|parent| &parent.kind) {
            Some(StmtKind::With { items, .. }) => items.iter().for_each(|(of, _)| look(*of)),
            Some(StmtKind::Try(tried)) if std::ptr::eq(step.block, tried.body.as_slice()) => {
                tried.handlers.iter().filter_map(|handler| handler.class).for_each(&mut look);
            }
            _ => {}
        }
    }
    found
}

impl<'a> World<'a> {
    fn runs_code(&self, exprs: &Exprs, id: ExprId) -> bool {
        let found = &self.units[PROGRAM].found;
        let ExprKind::Call(call) = &exprs[id].kind else {
            return matches!(exprs[id].kind, ExprKind::Await(_) | ExprKind::Yield(_) | ExprKind::Named(..));
        };
        match &exprs[call.callee].kind {
            ExprKind::Name(name) => found.bound(name).is_some() || !self.has_library(name),
            ExprKind::Attribute(_, name) => found.classes.iter().any(|(class, _)| {
                class.body.iter().any(|stmt| matches!(&stmt.kind, StmtKind::Function(f) if f.name == *name))
            }),
            _ => true,
        }
    }

    pub(crate) fn may_change(&self, exprs: &Exprs, steps: &[ExprId], id: ExprId) -> bool {
        let is_path = matches!(exprs[id].kind, ExprKind::Attribute(..));
        let mut found = false;
        for step in steps {
            walk(exprs, *step, &mut |one| {
                let is_named = matches!(exprs[one].kind, ExprKind::Named(..));
                found |= is_named || (is_path && self.runs_code(exprs, one));
            });
        }
        found
    }

    fn is_computed(&self, exprs: &Exprs, id: ExprId) -> bool {
        let ExprKind::Attribute(of, name) = &exprs[id].kind else {
            return false;
        };
        let is_it = |stmt: &Stmt| match &stmt.kind {
            StmtKind::Function(f) => f.name == *name && crate::funcs::has(exprs, &f.decorators, "property"),
            _ => false,
        };
        let mut classes = self.units[PROGRAM].found.classes.iter();
        classes.any(|(class, _)| class.body.iter().any(is_it)) || self.is_computed(exprs, *of)
    }

    pub(crate) fn unused_name(&self, body: &[Stmt], base: &str) -> String {
        let (exprs, found) = (&self.units[PROGRAM].module.exprs, &self.units[PROGRAM].found);
        let mut taken: BTreeSet<Name> = stored(exprs, body);
        each_expr(exprs, body, &mut |id| taken.extend(exprs[id].name().cloned()));
        let is_free = |name: &String| {
            !taken.contains(name.as_str()) && found.bound(name).is_none() && !self.has_library(name)
        };
        let more = (2..).map(|number| format!("{base}_{number}"));
        std::iter::once(base.to_owned()).chain(more).find(is_free).unwrap_or_default()
    }

    pub(crate) fn not_none_before(&self, span: Span, is_kept: bool) -> Option<Fix> {
        let module: &'a ast::Module = self.units[PROGRAM].module;
        let (exprs, sources) = (&module.exprs, self.input.sources);
        let spot = Spot::of(module, sources, span)?;
        let written = sources.text(span);
        if is_dotted(exprs, spot.id) && !self.is_computed(exprs, spot.id) {
            let is_changed = self.may_change(exprs, &spot.first, spot.id);
            return (!is_changed).then(|| spot.asserted(exprs, sources, written)).flatten();
        }
        let can_name = matches!(
            exprs[spot.id].kind,
            ExprKind::Call(_) | ExprKind::Subscript(..) | ExprKind::Attribute(..)
        );
        if !is_kept || !can_name || !spot.first.is_empty() {
            return None;
        }
        let (name, indent) = (self.unused_name(spot.path.first()?.block, "found"), &spot.indent);
        let text = format!("{name} = {written}\n{indent}assert {name} is not None\n{indent}");
        let edits = vec![Edit { span: spot.stmt.span.at_start(), text }, Edit { span, text: name }];
        Some(Fix::unsafe_one(CHECKS, edits))
    }
}

struct Spot<'a> {
    path: Vec<Step<'a>>,
    stmt: &'a Stmt,
    id: ExprId,
    first: Vec<ExprId>,
    indent: String,
}

impl<'a> Spot<'a> {
    fn of(module: &'a ast::Module, sources: &Sources, span: Span) -> Option<Self> {
        let exprs = &module.exprs;
        let whole = path_to(&module.body, span.start);
        let path = within(&whole).to_vec();
        let stmt = path.last()?.stmt();
        let indent = sources.indent(stmt.span)?.to_owned();
        let roots = match &stmt.kind {
            StmtKind::With { items, .. } => items.iter().take(1).map(|(of, _)| *of).collect(),
            _ => parts(stmt),
        };
        let mut id = None;
        for root in &roots {
            walk(exprs, *root, &mut |one| id = id.or((exprs[one].span == span).then_some(one)));
        }
        let id = id?;
        let first = before(exprs, &roots, id)?;
        let is_chained = !span.in_program() || sources.text(stmt.span).starts_with("elif");
        let is_whole = !is_chained && is_taken_whole(stmt) && !is_none_caught(exprs, &path);
        is_whole.then_some(Self { path, stmt, id, first, indent })
    }

    fn asserted(&self, exprs: &Exprs, sources: &Sources, written: &str) -> Option<Fix> {
        if is_asserted(exprs, sources, self.path.last()?, written) {
            return None;
        }
        let text = format!("assert {written} is not None\n{}", self.indent);
        Some(Fix::unsafe_one(CHECKS, vec![Edit { span: self.stmt.span.at_start(), text }]))
    }
}

fn is_asserted(exprs: &Exprs, sources: &Sources, step: &Step, written: &str) -> bool {
    let above = step.at.checked_sub(1).map(|at| &step.block[at].kind);
    let Some(StmtKind::Assert(test, None)) = above else {
        return false;
    };
    match &exprs[*test].kind {
        ExprKind::Compare(left, rest) => {
            let is_none = |id: ExprId| matches!(exprs[id].kind, ExprKind::Literal(Literal::None));
            sources.text(exprs[*left].span) == written
                && matches!(rest.as_slice(), [(Compare::IsNot, one)] if is_none(*one))
        }
        _ => false,
    }
}

fn mentions(exprs: &Exprs, stmt: &Stmt, name: &str) -> bool {
    let mut found = false;
    each_expr(exprs, std::slice::from_ref(stmt), &mut |id| {
        found |= exprs[id].name().is_some_and(|one| **one == *name);
    });
    found
}

fn is_given_plainly(exprs: &Exprs, body: &[Stmt], name: &str, place: u32) -> bool {
    let (mut is_plain, mut is_before) = (true, false);
    each_stmt(body, &mut |stmt| {
        let is_it = |id: &ExprId| exprs[*id].name().is_some_and(|one| **one == *name);
        match &stmt.kind {
            StmtKind::Assign(targets, _) if matches!(targets.as_slice(), [one] if is_it(one)) => {
                is_before |= stmt.span.start < place;
            }
            StmtKind::Function(inside) => {
                is_plain &= !inside.body.iter().any(|stmt| mentions(exprs, stmt, name));
            }
            StmtKind::Class(_) => is_plain = false,
            _ => is_plain &= !stored_here(exprs, stmt).contains(name),
        }
    });
    is_plain && is_before
}

pub fn started(
    module: &ast::Module,
    sources: &Sources,
    (name, kind): (&str, &str),
    span: Span,
) -> Option<Fix> {
    let exprs = &module.exprs;
    let spot = Spot::of(module, sources, span)?;
    let top = spot.path.first()?;
    let first = top.block[..=top.at].iter().find(|stmt| mentions(exprs, stmt, name))?;
    let is_open = !first.blocks().is_empty() && is_given_plainly(exprs, top.block, name, span.start);
    let indent = sources.indent(first.span).filter(|_| is_open)?;
    let mut edits = spot.asserted(exprs, sources, name)?.edits;
    let text = format!("{name}: {kind} | None = None\n{indent}");
    edits.insert(0, Edit { span: first.span.at_start(), text });
    let told = format!(
        "start `{name}` as None and check it here: the program stops here when no path has assigned it"
    );
    Some(Fix::unsafe_one(told, edits))
}
