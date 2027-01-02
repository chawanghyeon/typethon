use resolve::{Bound, FORMS};
use types::syntax::diagnostics::{Code, Edit, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, StmtKind as Written};
use types::{ClassId, Copied, Type};

use crate::name::names::classes;
use crate::read::given::stored;
use crate::world::{PROGRAM, World};

const DEEPCOPY: &str = "deepcopy";

const FUTURE: &str = "from __future__ ";

pub(super) const HOMES: [(&str, &[&str]); 4] = [
    ("dataclasses", &["asdict", "astuple", "dataclass", "field", "fields", "is_dataclass", "replace"]),
    ("typethon", &["borrow", "inout", "own"]),
    ("abc", &["ABC", "abstractmethod"]),
    (
        "typing",
        &[
            "Annotated",
            "Any",
            "ClassVar",
            "Final",
            "Generic",
            "Literal",
            "NamedTuple",
            "Never",
            "NewType",
            "NoReturn",
            "NotRequired",
            "ParamSpec",
            "Protocol",
            "Self",
            "TypeAlias",
            "TypeVar",
            "TypedDict",
            "Union",
            "override",
        ],
    ),
];

impl World<'_> {
    pub(crate) fn import_edit(&self, unit: usize, line: &str) -> Option<Edit> {
        let module = &self.units[unit].module;
        let is_text = |stmt: &ast::Stmt| {
            matches!(&stmt.kind, Written::Expr(id)
                if matches!(module.exprs[*id].kind, Ast::Literal(Literal::Str(_))))
        };
        let from = |stmt: &ast::Stmt, home: &str| matches!(&stmt.kind, Written::Import(one) if one.level == 0 && one.from.as_deref() == Some(home));
        if let Some((home, name)) = line.strip_prefix("from ").and_then(|rest| rest.split_once(" import ")) {
            let top = module
                .body
                .iter()
                .take_while(|stmt| matches!(stmt.kind, Written::Import(_)) || is_text(stmt));
            let listed = top.filter(|stmt| from(stmt, home)).find_map(|stmt| match &stmt.kind {
                Written::Import(one) => one.names.last(),
                _ => None,
            });
            if let Some(last) = listed.filter(|last| &*last.name != "*") {
                return Some(Edit { span: last.span.at_end(), text: format!(", {name}") });
            }
        }
        let is_first = line.starts_with(FUTURE);
        let is_above = |stmt: &&ast::Stmt| is_text(stmt) || !is_first && from(stmt, "__future__");
        let first = module.body.iter().find(|stmt| !is_above(stmt))?;
        Some(Edit { span: first.span.at_start(), text: format!("{line}\n") })
    }

    fn is_open_file(&self, of: &Type) -> bool {
        let decl = of.class().map(|class| self.infos[large(class.0)].decl);
        decl.is_some() && decl == self.library_class(classes::OPEN_FILE)
    }

    pub fn holds_open(&self, all: &[Type]) -> bool {
        self.classes.reaches(all.to_vec(), |one| self.is_open_file(one))
    }

    pub fn copied(&self) -> Copied {
        let is_plain = |class: &ClassId| {
            let info = &self.infos[large(class.0)];
            let decl = &self.class_decls[info.decl];
            !decl.in_program()
                && !self.classes[*class].borrows
                && matches!(&*decl.decl.name, "list" | "dict" | "set")
                && info.args.iter().all(|arg| self.classes.is_shared(arg))
        };
        let is_ending = |one: &Type| {
            let class = one.class().map(|class| &self.class_decls[self.infos[large(class.0)].decl]);
            class.is_some_and(|class| class.in_program() && class.method("__del__").is_some())
                || self.is_open_file(one)
        };
        let ends = |class: &ClassId| {
            let of = Type::Class(*class, self.classes[*class].name.clone());
            self.classes.reaches(vec![of], is_ending)
        };
        let all = || (0..self.infos.len()).map(|at| ClassId(small(at)));
        let home = (self.input.home_of)(DEEPCOPY).unwrap_or_default();
        let found = &self.units[PROGRAM].found;
        let exprs = &self.units[PROGRAM].module.exprs;
        let is_hidden = |decl: &ast::Function| {
            decl.params.iter().any(|param| param.name == home) || stored(exprs, &decl.body).contains(&home)
        };
        let is_free = found.bound(&home).is_none() && exprs.iter().any(|expr| expr.name() == Some(&home));
        let mut decls = self.funcs.iter().filter(|func| func.scope.in_program()).filter_map(|func| func.decl);
        let is_taken = is_free || decls.any(is_hidden);
        let (call, line, is_there) = if is_taken {
            let line = format!("from {home} import {DEEPCOPY}");
            (DEEPCOPY.to_owned(), line, found.bound(DEEPCOPY).is_some())
        } else {
            (format!("{home}.{DEEPCOPY}"), format!("import {home}"), found.bound(&home).is_some())
        };
        Copied {
            plain: all().filter(is_plain).collect(),
            ending: all().filter(ends).collect(),
            import: self.import_edit(0, &line).filter(|_| !is_there),
            call,
            home,
        }
    }

    pub fn type_imports(&self, unit: usize, written: &str) -> Vec<Edit> {
        let words: Vec<&str> = written.split(|c: char| !c.is_alphanumeric() && c != '_').collect();
        let is_missing = |name: &&&str| {
            words.contains(name) && self.units[unit].found.bound(&Name::from(**name)).is_none()
        };
        let line = |home: &str, name: &str| self.import_edit(unit, &format!("from {home} import {name}"));
        let named = |(home, names): &(&str, &[&str])| -> Vec<Edit> {
            names.iter().filter(is_missing).filter_map(|name| line(home, name)).collect()
        };
        let mut found: Vec<Edit> = HOMES.iter().flat_map(named).collect();
        for name in FORMS.iter().filter(is_missing) {
            found.extend((self.input.home_of)(name).and_then(|home| line(&home, name)));
        }
        found
    }

    pub(crate) fn absent_name(&mut self, id: ast::ExprId) -> bool {
        match &self.units[PROGRAM].module.exprs[id].kind {
            Ast::Name(name) => self.absent(name, self.units[PROGRAM].module.exprs[id].span),
            _ => false,
        }
    }

    pub fn absent(&mut self, name: &Name, span: Span) -> bool {
        if !span.in_program() || self.units[PROGRAM].found.bound(name).is_some() {
            return false;
        }
        let known = HOMES.iter().find(|(_, names)| names.contains(&&**name)).map(|(home, _)| (*home).into());
        let Some(home) = known.or_else(|| (self.input.home_of)(name)) else {
            return false;
        };
        let (span, text, line) = if home == *name {
            let (span, used) = self.read_through(name, span);
            (span, format!("`{used}` is used without `import {name}`"), format!("import {name}"))
        } else {
            (span, format!("`{name}` is used without an import"), format!("from {home} import {name}"))
        };
        let edits = self.import_edit(0, &line).into_iter().collect();
        self.error_with(Code::MissingImport, span, text, Fix::safe(format!("add `{line}`"), edits));
        true
    }

    fn read_through(&self, name: &Name, span: Span) -> (Span, String) {
        let exprs = &self.units[PROGRAM].module.exprs;
        let whole = exprs.iter().find(|expr| match &expr.kind {
            Ast::Attribute(of, _) => exprs[*of].span == span,
            _ => false,
        });
        whole.map_or_else(
            || (span, name.to_string()),
            |whole| (whole.span, self.input.sources.text(whole.span).to_owned()),
        )
    }

    pub(crate) fn decorator_imports(&mut self) {
        let mut all = Vec::new();
        decorators_of(&self.units[PROGRAM].module.body, &mut all);
        for id in all {
            let exprs = &self.units[PROGRAM].module.exprs;
            let named = match &exprs[id].kind {
                Ast::Call(call) => call.callee,
                _ => id,
            };
            if !self.absent_name(named) {
                self.not_applied(id);
            }
        }
        let mut typed = Vec::new();
        typed_decorators(&self.units[PROGRAM].module.body, &mut typed);
        typed.into_iter().for_each(|id| self.not_around(id));
    }

    fn class_around(&self, id: ast::ExprId) -> Option<Name> {
        let exprs = &self.units[PROGRAM].module.exprs;
        let callee = match &exprs[id].kind {
            Ast::Call(call) => call.callee,
            _ => id,
        };
        let (unit, bound) = match &exprs[callee].kind {
            Ast::Name(name) => self.bound(PROGRAM, name)?,
            Ast::Attribute(of, name) => self.member(self.module_unit(PROGRAM, exprs[*of].name()?)?, name)?,
            _ => return None,
        };
        let Bound::Class(at) = bound else { return None };
        (unit != PROGRAM).then(|| self.class_decls[self.units[unit].classes + at].decl.name.clone())
    }

    fn not_around(&mut self, id: ast::ExprId) {
        let Some(name) = self.class_around(id) else { return };
        let span = self.units[PROGRAM].module.exprs[id].span;
        let text = format!("`{name}` decorates only a plain function of the top level, as its one decorator");
        let help = "write a plain `def` at the top of the file, without `async`, for the part whose results it keeps";
        self.error_with(Code::UnsupportedSyntax, span, text, Fix::help(help));
    }

    fn not_outside(&mut self, id: ast::ExprId) {
        let unit = &self.units[PROGRAM];
        let exprs = &unit.module.exprs;
        let is_setter = matches!(&exprs[id].kind, Ast::Attribute(_, name) if **name == *"setter");
        let root = ast::root_name(exprs, id).and_then(|name| unit.found.bound(name));
        if is_setter || !matches!(root, Some(Bound::Value(_))) {
            return;
        }
        let (span, text) =
            (exprs[id].span, "a Python package decorates a method, a class or a function inside a function");
        let help = "decorate a function of the top level, or call the decorator on a function";
        self.error_with(Code::UnsupportedSyntax, span, text, Fix::help(help));
    }

    fn not_applied(&mut self, id: ast::ExprId) {
        let unit = &self.units[PROGRAM];
        let exprs = &unit.module.exprs;
        let Some(name) = ast::decorator_name(exprs, id) else {
            return self.not_outside(id);
        };
        let is_mark = match unit.found.bound(name) {
            Some(Bound::From(..) | Bound::Module(_)) => true,
            Some(_) => false,
            None => ["property", "staticmethod", "classmethod"].contains(&&**name),
        };
        if is_mark {
            return;
        }
        let (span, text) = (exprs[id].span, format!("`{name}` decorates a method or a class"));
        let fix =
            Fix::help(format!("decorate a function of the top level, or call `{name}` on the function"));
        self.error_with(Code::UnsupportedSyntax, span, text, fix);
    }
}

fn decorators_of(body: &[ast::Stmt], all: &mut Vec<ast::ExprId>) {
    for stmt in body {
        match &stmt.kind {
            Written::Function(one) => all.extend(&one.decorators),
            Written::Class(one) => {
                all.extend(&one.decorators);
                decorators_of(&one.body, all);
            }
            _ => {}
        }
    }
}

fn typed_decorators(body: &[ast::Stmt], all: &mut Vec<ast::ExprId>) {
    for stmt in body {
        match &stmt.kind {
            Written::Function(one) if one.result.is_some() => all.extend(&one.decorators),
            Written::Class(one) => typed_decorators(&one.body, all),
            _ => {}
        }
    }
}

pub(super) fn names_of(module: &str) -> Option<&'static [&'static str]> {
    HOMES.iter().find(|(home, _)| *home == module).map(|(_, names)| *names)
}
