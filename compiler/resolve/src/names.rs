use std::collections::{HashMap, HashSet};

use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{ExprId, ExprKind, Exprs, Function, Literal, Name, Stmt, StmtKind};

use crate::{File, Folded, entry, fold};

const TOP_LEVEL: &str = "the top level holds def, class, imports, `NAME = value`, statements that run when the module loads \
and the `if __name__ == \"__main__\"` guard";
const CONSTANT: &str =
    "a module constant is built from literals, operators, tuples and earlier module constants";

pub struct Constant {
    pub name: Name,
    pub value: Literal,
    pub annotation: Option<ExprId>,
    pub written: ExprId,
    pub changes: bool,
}

pub struct Resolved<'a> {
    pub functions: Vec<(&'a Function, Span)>,
    pub constants: Vec<Constant>,
    pub guard: Option<&'a [Stmt]>,
    named: HashMap<Name, usize>,
    valued: HashMap<Name, usize>,
    failed: HashSet<Name>,
}

impl Resolved<'_> {
    pub fn function(&self, name: &str) -> Option<usize> {
        self.named.get(name).copied()
    }

    pub fn constant(&self, name: &str) -> Option<usize> {
        self.valued.get(name).copied()
    }

    pub fn is_failed(&self, name: &str) -> bool {
        self.failed.contains(name)
    }
}

struct Reader<'a, 'f> {
    file: &'f mut File<'a>,
    found: Resolved<'a>,
    changed: HashSet<Name>,
}

pub fn resolve<'a>(file: &mut File<'a>) -> Resolved<'a> {
    let body = &file.module.body;
    let mut changed = HashSet::new();
    globals_of(body, &mut changed);
    for stmt in body {
        if let StmtKind::If { test, then, .. } = &stmt.kind
            && entry::tests_name(&file.module.exprs, *test)
        {
            stored_in(&file.module.exprs, then, &mut changed);
        }
    }
    let found = Resolved {
        functions: Vec::new(),
        constants: Vec::new(),
        guard: None,
        named: HashMap::new(),
        valued: HashMap::new(),
        failed: HashSet::new(),
    };
    let mut reader = Reader { file, found, changed };
    for stmt in body {
        if let StmtKind::Function(function) = &stmt.kind {
            reader.function(function, stmt.span);
        }
    }
    for (at, stmt) in body.iter().enumerate() {
        reader.top_level(at, stmt);
    }
    let mut found = reader.found;
    entry::guard(file, &mut found);
    found
}

fn globals_of(body: &[Stmt], found: &mut HashSet<Name>) {
    for stmt in body {
        match &stmt.kind {
            StmtKind::Global(names) => found.extend(names.iter().cloned()),
            StmtKind::Function(f) => globals_of(&f.body, found),
            StmtKind::If { then, other, .. } => [then, other].into_iter().for_each(|b| globals_of(b, found)),
            StmtKind::For { inside, .. } | StmtKind::While(_, inside) => {
                [&inside.body, &inside.other].into_iter().for_each(|b| globals_of(b, found));
            }
            _ => {}
        }
    }
}

fn stored_in(exprs: &Exprs, body: &[Stmt], found: &mut HashSet<Name>) {
    let mut keep = |target: &ExprId| {
        if let ExprKind::Name(name) = &exprs[*target].kind {
            found.insert(name.clone());
        }
    };
    for stmt in body {
        match &stmt.kind {
            StmtKind::Assign(targets, _) => targets.iter().for_each(&mut keep),
            StmtKind::Augmented(target, ..) | StmtKind::For { target, .. } => keep(target),
            _ => {}
        }
    }
    for stmt in body {
        match &stmt.kind {
            StmtKind::If { then, other, .. } => {
                [then, other].into_iter().for_each(|b| stored_in(exprs, b, found));
            }
            StmtKind::For { inside, .. } | StmtKind::While(_, inside) => {
                [&inside.body, &inside.other].into_iter().for_each(|b| stored_in(exprs, b, found));
            }
            _ => {}
        }
    }
}

impl<'a> Reader<'a, '_> {
    fn error(&mut self, found: Diagnostic) {
        self.file.errors.push(found);
    }

    fn function(&mut self, function: &'a Function, span: Span) {
        let name = &function.name;
        if self.found.function(name).is_some() {
            let fix = Fix::help("give each function its own name");
            self.error(
                Diagnostic::new(Code::NameConflict, span, format!("`{name}` is defined twice")).with(fix),
            );
            return;
        }
        self.found.named.insert(name.clone(), self.found.functions.len());
        self.found.functions.push((function, span));
    }

    fn top_level(&mut self, at: usize, stmt: &'a Stmt) {
        match &stmt.kind {
            StmtKind::Function(_) | StmtKind::Pass => {}
            StmtKind::Expr(id) if at == 0 && self.is_text(*id) => {}
            StmtKind::Assign(targets, value) => match targets.as_slice() {
                [target] => self.constant(stmt, *target, None, *value),
                _ => self.error(Diagnostic::new(Code::InvalidTopLevel, stmt.span, TOP_LEVEL)),
            },
            StmtKind::Annotated { target, annotation, value: Some(value) } => {
                self.constant(stmt, *target, Some(*annotation), *value);
            }
            StmtKind::If { test, .. } if entry::tests_name(&self.file.module.exprs, *test) => {}
            _ => self.error(Diagnostic::new(Code::InvalidTopLevel, stmt.span, TOP_LEVEL)),
        }
    }

    fn is_text(&self, id: ExprId) -> bool {
        matches!(self.file.module.exprs[id].kind, ExprKind::Literal(Literal::Str(_)))
    }

    fn constant(&mut self, stmt: &Stmt, target: ExprId, annotation: Option<ExprId>, written: ExprId) {
        let exprs = &self.file.module.exprs;
        let ExprKind::Name(name) = &exprs[target].kind else {
            return self.error(Diagnostic::new(Code::InvalidTopLevel, stmt.span, TOP_LEVEL));
        };
        if self.found.function(name).is_some() {
            let text = format!("`{name}` is already a name");
            let fix = Fix::help("choose another constant name");
            return self.error(Diagnostic::new(Code::NameConflict, exprs[written].span, text).with(fix));
        }
        let constants = &self.found.constants;
        let names = &self.found.valued;
        let known = |name: &str| names.get(name).map(|at| constants[*at].value.clone());
        let folded = fold(&Folded { exprs, names: &known, allowed: CONSTANT }, written);
        if let Some(at) = self.found.constant(name) {
            return self.again(at, stmt, folded.ok());
        }
        match folded {
            Ok(value) => {
                self.found.valued.insert(name.clone(), self.found.constants.len());
                let changes = self.changed.contains(name);
                let name = name.clone();
                self.found.constants.push(Constant { name, value, annotation, written, changes });
            }
            Err(error) => {
                self.found.failed.insert(name.clone());
                self.error(error);
            }
        }
    }

    fn again(&mut self, at: usize, stmt: &Stmt, value: Option<Literal>) {
        let constant = &mut self.found.constants[at];
        let text = format!("`{}` is already a module constant", constant.name);
        let same = value.as_ref() == Some(&constant.value);
        if let Some(value) = value {
            constant.value = value;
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
