use std::collections::BTreeSet;
use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, ExprId, ExprKind, Many, Name, Stmt, StmtKind};
use types::{LocalId, Mode, Type};

use crate::Checked;
use crate::context::FnCx;
use declare::class::unset::is_docstring;
use declare::func::owning::OWN;
use declare::read::ahead::{path_to, within};
use declare::read::flow::{each_expr, each_stmt};
use declare::read::given::names_in;
use declare::world::PROGRAM;

const KEEPS_TYPE: &str = "a variable keeps one type";

const KEEPS_VALUE: &str = "the caller's variable does not change";

const CHANGING: [&str; 13] = [
    "add",
    "append",
    "clear",
    "discard",
    "extend",
    "insert",
    "pop",
    "popitem",
    "remove",
    "reverse",
    "setdefault",
    "sort",
    "update",
];

impl<'a> FnCx<'_, 'a> {
    fn word_of(&self, kind: &Type) -> String {
        let held = kind.without(|one| *one == Type::None);
        let shown = match held.class() {
            Some(class) => self.world.infos[large(class.0)].shown.to_string(),
            None => held.to_string(),
        };
        let whole = shown.split('[').next().unwrap_or("");
        whole.rsplit('.').next().unwrap_or("").to_lowercase()
    }

    pub(crate) fn named_by_type(&self, target: Span, got: &Type) -> Fix {
        self.named_by(target, &self.word_of(got))
    }

    pub(crate) fn renamed_items(&mut self, targets: &[ExprId], value: ExprId, before: usize) {
        let word = match &self.exprs[value].kind {
            ExprKind::Many { how: Many::List, .. } => "list",
            ExprKind::Many { how: Many::Set, .. } => "set",
            ExprKind::Many { how: Many::Dict, .. } => "dict",
            _ => return,
        };
        let [target] = targets else { return };
        let is_known = self.exprs[*target].name().is_some_and(|name| self.names.contains_key(name));
        let fix = self.named_by(self.exprs[*target].span, word);
        let (from, to) = (self.exprs[value].span.start, self.exprs[value].span.end);
        for error in self.world.errors[before..].iter_mut().filter(|_| is_known) {
            let is_item = error.code == Code::MismatchedTypes && (from..to).contains(&error.span.start);
            if is_item && error.fix.is_none() {
                error.fix = Some(fix.clone());
            }
        }
    }

    fn named_by(&self, target: Span, word: &str) -> Fix {
        let found = self.world.rebound(target, word);
        found.map_or_else(
            || Fix::help(format!("{KEEPS_TYPE}; give the new value a name of its own")),
            |(name, edits)| Fix::safe(format!("{KEEPS_TYPE}; name the new value `{name}`"), edits),
        )
    }

    fn rooted_at(&self, id: ExprId) -> Option<&Name> {
        match &self.exprs[id].kind {
            ExprKind::Name(name) => Some(name),
            ExprKind::Attribute(of, _) | ExprKind::Subscript(of, _) => self.rooted_at(*of),
            _ => None,
        }
    }

    pub(crate) fn changes_items(&self, target: ExprId, body: &[Stmt]) -> bool {
        let mut names = BTreeSet::new();
        names_in(self.exprs, target, &mut names);
        let is_part = |id: ExprId| {
            matches!(self.exprs[id].kind, ExprKind::Attribute(..) | ExprKind::Subscript(..))
                && self.rooted_at(id).is_some_and(|name| names.contains(name))
        };
        let mut changes = false;
        each_stmt(body, &mut |stmt| match &stmt.kind {
            StmtKind::Assign(all, _) | StmtKind::Delete(all) => changes |= all.iter().any(|id| is_part(*id)),
            StmtKind::Augmented(into, ..) | StmtKind::Annotated { target: into, .. } => {
                changes |= self.rooted_at(*into).is_some_and(|name| names.contains(name));
            }
            _ => {}
        });
        each_expr(self.exprs, body, &mut |id| {
            if let ExprKind::Call(call) = &self.exprs[id].kind
                && let ExprKind::Attribute(_, name) = &self.exprs[call.callee].kind
            {
                changes |= CHANGING.contains(&&**name) && is_part(call.callee);
            }
        });
        changes
    }

    pub(crate) fn reassigned(&mut self, name: &Name, local: LocalId, target: ExprId) -> Checked<()> {
        let kind = self.locals[large(local.0)].kind.clone();
        let is_read = self.scope.in_program() && self.modes.get(large(local.0)) == Some(&Mode::Read);
        let is_shared = self.world.classes.is_shared(&kind) && !self.is_any_read(local);
        if !is_read || is_shared || self.is_walked(name) {
            return Ok(());
        }
        let span = self.exprs[target].span;
        let fix = match self.world.rebound(span, "new") {
            Some((made, edits)) => {
                Some(Fix::safe(format!("{KEEPS_VALUE}; name the new value `{made}`"), edits))
            }
            None => self.told_filled(name, span).or_else(|| self.started_from(name, &kind)),
        };
        let fix = fix
            .unwrap_or_else(|| Fix::help(format!("give the new value a name of its own, as {KEEPS_VALUE}")));
        let text = format!("cannot change read-only parameter `{name}`");
        self.fail_with(Code::ReadonlyParameter, span, text, fix)
    }

    pub(crate) fn cannot_share(&mut self, name: &Name, target: ast::ExprId) -> Checked<types::ExprId> {
        let span = self.exprs[target].span;
        let text = format!("`{name}` holds a list that owns its items, and this one borrows its items");
        let fix = match self.world.rebound(span, "new") {
            Some((made, edits)) => {
                let why = format!("the two lists cannot share a name; name the new value `{made}`");
                Fix::safe(why, edits)
            }
            None => Fix::help("the two lists cannot share a name; give the new one a name of its own"),
        };
        self.bind(name, Type::Unknown, target);
        self.fail_with(Code::BorrowedMutation, span, text, fix)
    }

    fn told_filled(&self, name: &Name, target: Span) -> Option<Fix> {
        let param = self.world.func(self.id).decl?.params.iter().find(|param| param.name == *name)?;
        let is_none = |id: ExprId| matches!(self.exprs[id].kind, ExprKind::Literal(ast::Literal::None));
        param.default.filter(|id| is_none(*id))?;
        if self.changes_or_keeps(name) {
            return self.declared_as(name, OWN);
        }
        let whole = path_to(&self.world.units[PROGRAM].module.body, target.start);
        let path = within(&whole);
        let (given, around) = (path.last()?, path.get(path.len().checked_sub(2)?)?);
        let (StmtKind::Assign(_, value), StmtKind::If { test, then, other }) =
            (&given.stmt().kind, &around.stmt().kind)
        else {
            return None;
        };
        let sources = self.world.input.sources;
        let is_test = sources.text(self.exprs[*test].span) == format!("{name} is None");
        let (new, mut edits) = self.world.named_after(around, name)?;
        if !is_test || then.len() != 1 || !other.is_empty() {
            return None;
        }
        let value = sources.text(self.exprs[*value].span);
        let text = format!("{new} = {value} if {name} is None else {name}");
        edits.insert(0, Edit { span: around.stmt().span, text });
        Some(Fix::safe(format!("{KEEPS_VALUE}; name the value it gets `{new}`"), edits))
    }

    fn started_from(&self, name: &Name, kind: &Type) -> Option<Fix> {
        let is_many = ["list", "dict", "set"].into_iter().find_map(|many| self.world.args_as(kind, many));
        let is_copied = is_many.is_some_and(|args| args.iter().all(|one| self.world.classes.is_shared(one)));
        if !is_copied && self.changes_or_keeps(name) {
            return None;
        }
        let at = usize::from(self.body.first().is_some_and(|first| is_docstring(self.exprs, first)));
        let body: &'a [Stmt] = &self.body[at..];
        let first = body.first()?;
        let (new, mut edits) = self.world.named_in(body, name, "new")?;
        let indent = self.world.input.sources.indent(first.span)?;
        let (from, how) =
            if is_copied { (format!("{name}.copy()"), "a copy of it") } else { (name.to_string(), "it") };
        edits.insert(0, Edit { span: first.span.at_start(), text: format!("{new} = {from}\n{indent}") });
        Some(Fix::safe(format!("{KEEPS_VALUE}; start `{new}` from {how}"), edits))
    }

    fn changes_or_keeps(&self, name: &Name) -> bool {
        let is_it = |id: ExprId| self.exprs[id].name() == Some(name);
        let is_part = |id: ExprId| {
            let is_inside = matches!(self.exprs[id].kind, ExprKind::Attribute(..) | ExprKind::Subscript(..));
            is_inside && self.rooted_at(id) == Some(name)
        };
        let mut found = false;
        each_stmt(self.body, &mut |stmt| {
            found |= match &stmt.kind {
                StmtKind::Return(Some(value)) => is_it(*value),
                StmtKind::Assign(targets, value) => {
                    targets.iter().any(|id| is_part(*id))
                        || (is_it(*value) && targets.iter().any(|id| self.exprs[*id].name().is_none()))
                }
                StmtKind::Augmented(target, ..) => is_it(*target) || is_part(*target),
                StmtKind::Delete(targets) => targets.iter().any(|id| is_part(*id)),
                _ => false,
            };
        });
        each_expr(self.exprs, self.body, &mut |id| {
            found |= match &self.exprs[id].kind {
                ExprKind::Attribute(_, method) => CHANGING.contains(&&**method) && is_part(id),
                ExprKind::Yield(Some(value)) => is_it(*value),
                _ => false,
            };
        });
        found
    }
}
