use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{
    Binary, Call, Class, ExprId, ExprKind, Exprs, FORMS, Function, Import, ImportName, Literal, Name, Stmt,
    StmtKind,
};

use crate::exports::exports;
use crate::runs::{Load, Scopes, is_run, names_bound, names_changed};
use crate::{File, Folded, entry, fold};

const TOP_LEVEL: &str = "the top level holds def, class, imports, `NAME = value`, statements that run when the module loads \
and the `if __name__ == \"__main__\"` guard";
const CONSTANT: &str =
    "a module constant is built from literals, operators, tuples and earlier module constants";

pub struct ModuleValue {
    pub name: Name,
    pub start: Option<Literal>,
    pub annotation: Option<ExprId>,
    pub written: ExprId,
    pub target: ExprId,
    pub changes: bool,
}

const BUILT: [&str; 11] =
    ["list", "dict", "set", "frozenset", "tuple", "int", "str", "float", "bool", "bytes", "bytearray"];

fn first_part(name: &str) -> &str {
    name.split('.').next().unwrap_or(name)
}

#[derive(Debug, Clone, PartialEq)]
pub enum Bound {
    Function(usize),
    Class(usize),
    Value(usize),
    From(Name, Name),
    Module(Name),
    Var(ExprId),
    Alias(ExprId),
}

pub struct Resolved<'a> {
    pub functions: Vec<(&'a Function, Span)>,
    pub classes: Vec<(&'a Class, Span)>,
    pub values: Vec<ModuleValue>,
    pub loads: Vec<Load<'a>>,
    pub guard: Option<&'a [Stmt]>,
    pub exported: BTreeSet<Name>,
    pub lacking: BTreeMap<Name, Name>,
    named: BTreeMap<Name, Bound>,
    failed: BTreeSet<Name>,
}

impl Resolved<'_> {
    pub fn aliases(&self) -> impl Iterator<Item = &Name> {
        self.named.iter().filter(|(_, bound)| matches!(bound, Bound::Alias(_))).map(|(name, _)| name)
    }

    pub fn bound(&self, name: &str) -> Option<&Bound> {
        self.named.get(name)
    }

    pub fn names(&self) -> impl Iterator<Item = &Name> {
        self.named.keys()
    }

    pub fn is_failed(&self, name: &str) -> bool {
        self.failed.contains(name)
    }

    pub fn value(&self, name: &str) -> Option<usize> {
        match self.named.get(name) {
            Some(Bound::Value(at)) => Some(*at),
            _ => None,
        }
    }
}

struct Reader<'a, 'f> {
    file: &'f mut File<'a>,
    found: Resolved<'a>,
    changed: BTreeSet<Name>,
    scopes: Scopes,
}

pub fn resolve<'a>(file: &mut File<'a>) -> Resolved<'a> {
    let body = &file.module.body;
    let mut changed = BTreeSet::new();
    globals_of(body, &mut changed);
    for stmt in body {
        if let StmtKind::If { test, then, .. } = &stmt.kind
            && entry::tests_name(&file.module.exprs, *test)
        {
            then.iter().for_each(|one| changed.extend(names_changed(&file.module.exprs, one)));
        }
    }
    let found = Resolved {
        functions: Vec::new(),
        classes: Vec::new(),
        values: Vec::new(),
        loads: Vec::new(),
        guard: None,
        exported: BTreeSet::new(),
        lacking: BTreeMap::new(),
        named: BTreeMap::new(),
        failed: BTreeSet::new(),
    };
    let scopes = Scopes::of(&file.module.exprs, body);
    let mut reader = Reader { file, found, changed, scopes };
    for stmt in body {
        match &stmt.kind {
            StmtKind::Function(function) => reader.function(function, stmt.span),
            StmtKind::Class(class) => reader.class(class, stmt.span),
            StmtKind::Import(import) => reader.import(import),
            _ => {}
        }
    }
    for (at, stmt) in body.iter().enumerate() {
        reader.top_level(at, stmt);
    }
    let mut found = reader.found;
    entry::guard(file, &mut found);
    exports(file, &found);
    if !file.module.span.in_program() {
        let is_part = |class: &&(&Class, Span)| {
            class.0.name.split_once("__").is_some_and(|(whole, _)| found.exported.contains(whole))
        };
        let parts: Vec<Name> =
            found.classes.iter().filter(is_part).map(|(one, _)| one.name.clone()).collect();
        found.exported.extend(parts);
    }
    found
}

pub(crate) fn globals_of(body: &[Stmt], found: &mut BTreeSet<Name>) {
    for stmt in body {
        match &stmt.kind {
            StmtKind::Global(names) => found.extend(names.iter().cloned()),
            StmtKind::Function(inner) => globals_of(&inner.body, found),
            StmtKind::Class(inner) => globals_of(&inner.body, found),
            _ => stmt.blocks().into_iter().for_each(|block| globals_of(block, found)),
        }
    }
}

fn called<'a>(exprs: &'a Exprs, id: ExprId, name: &str) -> Option<&'a Call> {
    match &exprs[id].kind {
        ExprKind::Call(call) if is_named(exprs, call.callee, name) => Some(call),
        _ => None,
    }
}

fn is_named(exprs: &Exprs, id: ExprId, name: &str) -> bool {
    matches!(&exprs[id].kind, ExprKind::Name(n) if **n == *name)
}

impl<'a> Reader<'a, '_> {
    fn error(&mut self, found: Diagnostic) {
        self.file.errors.push(found);
    }

    fn define(&mut self, name: &Name, bound: Bound, span: Span) -> bool {
        if matches!(self.found.bound(name), Some(Bound::Function(_) | Bound::Class(_))) {
            let what = if matches!(bound, Bound::Class(_)) { "class" } else { "function" };
            let fix = Fix::help(format!("give each {what} its own name"));
            let text = format!("`{name}` is defined twice");
            self.error(Diagnostic::new(Code::NameConflict, span, text).with(fix));
            return false;
        }
        self.found.named.insert(name.clone(), bound);
        true
    }

    fn function(&mut self, function: &'a Function, span: Span) {
        if self.define(&function.name, Bound::Function(self.found.functions.len()), span) {
            self.found.functions.push((function, span));
        }
    }

    fn class(&mut self, class: &'a Class, span: Span) {
        if self.define(&class.name, Bound::Class(self.found.classes.len()), span) {
            self.found.classes.push((class, span));
        }
    }

    fn import(&mut self, import: &Import) {
        for one in &import.names {
            let one: &ImportName = one;
            let bound = match &import.from {
                Some(from) => Bound::From(from.clone(), one.name.clone()),
                None if one.bound.is_some() => Bound::Module(one.name.clone()),
                None => Bound::Module(Name::from(first_part(&one.name))),
            };
            let named = one.bound.clone().unwrap_or_else(|| Name::from(first_part(&one.name)));
            self.found.named.insert(named, bound);
        }
    }

    fn is_known(&self, kind: &StmtKind) -> bool {
        match kind {
            StmtKind::Function(_) | StmtKind::Class(_) | StmtKind::Import(_) | StmtKind::Pass => true,
            StmtKind::If { test, .. } => entry::tests_name(&self.file.module.exprs, *test),
            _ => false,
        }
    }

    fn top_level(&mut self, at: usize, stmt: &'a Stmt) {
        match &stmt.kind {
            StmtKind::Alias { name, value } => {
                self.found.named.insert(name.clone(), Bound::Alias(*value));
            }
            StmtKind::Expr(id) if at == 0 && self.is_text(*id) => {}
            StmtKind::Assign(targets, value) if targets.len() == 1 => {
                self.assigned(stmt, targets[0], *value);
            }
            StmtKind::Annotated { target, annotation, value: Some(value) } => {
                self.annotated(stmt, *target, *annotation, *value);
            }
            kind if self.is_known(kind) => {}
            _ => self.run(stmt),
        }
    }

    fn run(&mut self, stmt: &'a Stmt) {
        if !is_run(stmt) {
            return self.error(Diagnostic::new(Code::InvalidTopLevel, stmt.span, TOP_LEVEL));
        }
        let exprs = &self.file.module.exprs;
        let mut bound = Vec::new();
        names_bound(exprs, stmt, &mut bound);
        let is_shown = matches!(stmt.kind, StmtKind::Assign(..));
        let mut gives = Vec::new();
        for (name, target) in bound {
            if let Some(at) = self.found.value(&name) {
                self.found.values[at].changes |= !gives.contains(&at);
                continue;
            }
            let is_defined = matches!(self.found.bound(&name), Some(Bound::Function(_) | Bound::Class(_)));
            let is_shown = is_shown && !name.trim_matches('_').is_empty();
            if is_defined || !is_shown && !self.scopes.is_read_outside(exprs, &name, stmt) {
                continue;
            }
            let at = self.found.values.len();
            gives.push(at);
            let changes = self.changed.contains(&name);
            self.found.named.insert(name.clone(), Bound::Value(at));
            let value = ModuleValue { name, start: None, annotation: None, written: target, target, changes };
            self.found.values.push(value);
        }
        self.found.loads.push(Load::Run(stmt, gives));
    }

    fn assigned(&mut self, stmt: &'a Stmt, target: ExprId, value: ExprId) {
        if !self.names_type(target, value) {
            self.value(stmt, target, None, value);
        }
    }

    fn annotated(&mut self, stmt: &'a Stmt, target: ExprId, annotation: ExprId, value: ExprId) {
        let exprs = &self.file.module.exprs;
        match &exprs[target].kind {
            ExprKind::Name(name)
                if is_named(exprs, annotation, "TypeAlias")
                    || (matches!(exprs[value].kind, ExprKind::Tuple(_)) && self.is_second_name(value)) =>
            {
                self.found.named.insert(name.clone(), Bound::Alias(value));
            }
            _ => {
                let told = Some(annotation).filter(|id| !is_named(exprs, *id, "Final"));
                self.value(stmt, target, told, value);
            }
        }
    }

    fn names_offered(&mut self, name: &Name, value: ExprId) -> bool {
        let exprs = &self.file.module.exprs;
        let text = |id: ExprId| match &exprs[id].kind {
            ExprKind::Literal(Literal::Str(text)) => Some(text.clone()),
            _ => None,
        };
        match (&**name, &exprs[value].kind) {
            ("__all__", ExprKind::List(all) | ExprKind::Tuple(all)) => {
                self.found.exported.extend(all.iter().filter_map(|one| text(*one)));
                true
            }
            ("__lacks__", ExprKind::Dict(all)) => {
                let told = all.iter().filter_map(|(name, why)| Some((text((*name)?)?, text(*why)?)));
                self.found.lacking.extend(told);
                true
            }
            _ => false,
        }
    }

    fn names_type(&mut self, target: ExprId, value: ExprId) -> bool {
        let exprs = &self.file.module.exprs;
        let ExprKind::Name(name) = &exprs[target].kind else {
            return false;
        };
        if self.names_offered(name, value) {
            return true;
        }
        let bound = if called(exprs, value, "TypeVar").is_some() {
            Bound::Var(value)
        } else if called(exprs, value, "NewType").is_some()
            || self.is_type(value)
            || self.is_second_name(value)
        {
            Bound::Alias(value)
        } else {
            return false;
        };
        self.found.named.insert(name.clone(), bound);
        true
    }

    fn is_second_name(&self, id: ExprId) -> bool {
        let exprs = &self.file.module.exprs;
        match &exprs[id].kind {
            ExprKind::Tuple(all) => !all.is_empty() && all.iter().all(|one| self.is_second_name(*one)),
            ExprKind::Name(name) => match self.found.bound(name) {
                Some(Bound::From(from, what)) => (self.file.defines)(from, what),
                Some(bound) => matches!(bound, Bound::Function(_) | Bound::Class(_) | Bound::Alias(_)),
                None if !exprs[id].span.in_program() => true,
                None => BUILT.contains(&&**name) || name.ends_with("Error") || name.ends_with("Exception"),
            },
            _ => false,
        }
    }

    fn is_members(&self, id: ExprId) -> bool {
        let exprs = &self.file.module.exprs;
        let class = exprs[id].name().and_then(|name| match self.found.bound(name)? {
            Bound::Class(at) => self.found.classes.get(*at),
            _ => None,
        });
        let ends = |base: &ExprId| {
            let name = exprs[*base].name().map_or("", |name| name);
            name.ends_with("Enum") || name.ends_with("Flag")
        };
        class.is_some_and(|(class, _)| class.bases.iter().any(ends))
    }

    fn is_type(&self, id: ExprId) -> bool {
        let exprs = &self.file.module.exprs;
        match &exprs[id].kind {
            ExprKind::Subscript(of, at) => self.is_type(*of) && !(self.is_text(*at) && self.is_members(*of)),
            ExprKind::Binary(Binary::BitOr, left, right) => self.is_type(*left) || self.is_type(*right),
            ExprKind::Name(name) => self.is_class(name) || self.is_form(name),
            _ => false,
        }
    }

    fn is_class(&self, name: &str) -> bool {
        match self.found.bound(name) {
            Some(Bound::From(from, what)) => (self.file.defines)(from, what),
            None => BUILT.contains(&name),
            bound => matches!(bound, Some(Bound::Class(_) | Bound::Alias(_))),
        }
    }

    fn is_form(&self, name: &str) -> bool {
        matches!(self.found.bound(name), Some(Bound::From(from, what))
            if FORMS.contains(&&**what)
                || &**from == "typing" && what.starts_with(|letter: char| letter.is_uppercase()))
    }

    fn is_text(&self, id: ExprId) -> bool {
        matches!(self.file.module.exprs[id].kind, ExprKind::Literal(Literal::Str(_)))
    }

    fn value(&mut self, stmt: &'a Stmt, target: ExprId, annotation: Option<ExprId>, written: ExprId) {
        let exprs = &self.file.module.exprs;
        let ExprKind::Name(name) = &exprs[target].kind else {
            return self.run(stmt);
        };
        if matches!(self.found.bound(name), Some(Bound::Function(_) | Bound::Class(_))) {
            let text = format!("`{name}` is already a name");
            let fix = Fix::help("choose another constant name");
            return self.error(Diagnostic::new(Code::NameConflict, exprs[written].span, text).with(fix));
        }
        let found = &self.found;
        let known = |name: &str| {
            let value = &found.values[found.value(name)?];
            value.start.clone().filter(|_| !value.changes)
        };
        let folded = fold(&Folded { exprs, names: &known, allowed: CONSTANT }, written);
        if let Some(at) = self.found.value(name) {
            return self.again(at, stmt, folded.ok());
        }
        let start = match folded {
            Ok(value) => Some(value),
            Err(error) if error.message == CONSTANT => None,
            Err(error) => {
                self.found.failed.insert(name.clone());
                return self.error(error);
            }
        };
        let changes = self.changed.contains(name);
        self.found.named.insert(name.clone(), Bound::Value(self.found.values.len()));
        let name = name.clone();
        self.found.loads.push(Load::Value(self.found.values.len()));
        self.found.values.push(ModuleValue { name, start, annotation, written, target, changes });
    }

    fn again(&mut self, at: usize, stmt: &Stmt, value: Option<Literal>) {
        let known = &mut self.found.values[at];
        let text = format!("`{}` is already a module constant", known.name);
        let same = value.is_some() && value == known.start;
        if value.is_some() {
            known.start = value;
        }
        let fix = if same {
            let end = Span { end: stmt.span.end + 1, ..stmt.span };
            let edit = Edit { span: end, text: String::new() };
            Fix::safe("take this one out, as it gives the same value again", vec![edit])
        } else {
            Fix::help("bind each constant once")
        };
        self.error(Diagnostic::new(Code::NameConflict, stmt.span, text).with(fix));
    }
}
