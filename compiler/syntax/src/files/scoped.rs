use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};

use diagnostics::{APART, Diagnostic};
use ruff_python_ast as py;
use ruff_python_ast::name::Name;
use ruff_python_ast::visitor::Visitor;
use ruff_python_ast::visitor::transformer::{
    Transformer, walk_except_handler, walk_expr, walk_pattern, walk_stmt,
};
use ruff_text_size::{Ranged, TextRange};

use crate::hoisted::{Given, Lifted, bound, homes, lifted_name};

use super::bound::{Bound, Inner, params, targets};
use super::linked::kept;
use super::nodes;
use super::table::{Meant, Table};

#[derive(Default)]
struct Scope {
    names: BTreeSet<String>,
    imports: BTreeMap<String, Meant>,
    shared: BTreeSet<String>,
    is_class: bool,
    reached: BTreeSet<String>,
}

pub(crate) struct Scoped<'t> {
    table: Option<&'t Table<'t>>,
    file: usize,
    text: &'t str,
    scopes: RefCell<Vec<Scope>>,
    pub(super) errors: RefCell<Vec<Diagnostic>>,
    pub(crate) lifted: RefCell<BTreeMap<String, py::Stmt>>,
    gone: RefCell<Vec<TextRange>>,
}

impl<'t> Scoped<'t> {
    pub(crate) fn new(table: Option<&'t Table<'t>>, file: usize, text: &'t str) -> Self {
        let (lifted, gone) = Default::default();
        Self { lifted, gone, table, file, text, scopes: RefCell::default(), errors: RefCell::default() }
    }

    fn meant(&self, name: &str) -> Option<Meant> {
        if name.contains(APART) {
            return None;
        }
        let scopes = self.scopes.borrow();
        let last = scopes.len().saturating_sub(1);
        let seen = scopes.iter().enumerate().rev().filter(|(at, scope)| !scope.is_class || *at == last);
        for (_, scope) in seen {
            if scope.names.contains(name) {
                return None;
            }
            if let Some(meant) = scope.imports.get(name) {
                return match self.table {
                    Some(table) => table.settled(meant.clone()),
                    None => Some(meant.clone()),
                };
            }
        }
        self.table?.meant(self.file, name)
    }

    fn in_class(&self) -> bool {
        self.scopes.borrow().last().is_some_and(|scope| scope.is_class)
    }

    fn own(&self, name: &str) -> Option<String> {
        match self.meant(name)? {
            Meant::Own(own) => Some(own),
            _ => None,
        }
    }

    fn renamed(&self, name: &mut py::Identifier) {
        if let Some(own) = self.own(name.as_str()).filter(|_| !self.in_class()) {
            name.id = Name::new(own);
        }
    }

    fn inside(&self, names: BTreeSet<String>, is_class: bool, each: impl FnOnce()) -> BTreeSet<String> {
        self.within(Scope { names, is_class, ..Scope::default() }, each)
    }

    fn within(&self, scope: Scope, each: impl FnOnce()) -> BTreeSet<String> {
        self.scopes.borrow_mut().push(scope);
        each();
        self.scopes.borrow_mut().pop().map_or_else(BTreeSet::new, |scope| scope.reached)
    }

    fn vars(of: Option<&py::TypeParams>) -> BTreeSet<String> {
        of.iter().flat_map(|all| &all.type_params).map(|one| one.name().to_string()).collect()
    }

    fn function(&self, one: &mut py::StmtFunctionDef) {
        one.decorator_list.iter_mut().for_each(|one| self.visit_decorator(one));
        self.renamed(&mut one.name);
        let of = &mut *one.parameters;
        let plain = of.posonlyargs.iter_mut().chain(&mut of.args).chain(&mut of.kwonlyargs);
        plain.filter_map(|one| one.default.as_mut()).for_each(|of| self.visit_expr(of));
        self.inside(Self::vars(one.type_params.as_deref()), false, || {
            one.type_params.iter_mut().for_each(|all| self.visit_type_params(all));
            self.visit_signature(&mut one.parameters);
            one.returns.iter_mut().for_each(|of| self.visit_annotation(of));
            let mut names = Bound::of(one.body.iter()).names;
            let (imports, shared) = self.imports_in(one);
            names.retain(|name| !imports.contains_key(name));
            names.extend(params(&one.parameters));
            let scope = Scope { names, imports, shared, ..Scope::default() };
            let reached = self.within(scope, || self.visit_body(&mut one.body));
            if !reached.is_empty() {
                one.body.insert(0, nodes::global(&reached, one.name.range));
            }
        });
    }

    fn imports_in(&self, one: &py::StmtFunctionDef) -> (BTreeMap<String, Meant>, BTreeSet<String>) {
        let mut inner = Inner::default();
        one.body.iter().for_each(|stmt| inner.visit_stmt(stmt));
        if inner.0.is_empty() {
            return Default::default();
        }
        let given = Given::of(one);
        let mut shared: BTreeSet<String> = given.shared().map(ToOwned::to_owned).collect();
        let Some(table) = self.table else {
            let found = Lifted::of(&given, &inner.0);
            self.gone.borrow_mut().extend(found.gone);
            self.lifted.borrow_mut().extend(found.imports);
            return (found.names, shared);
        };
        let mut names: BTreeMap<String, Meant> = BTreeMap::new();
        for stmt in inner.0 {
            let mut told = BTreeMap::new();
            table.import_read(self.file, stmt, &mut told);
            for (name, meant) in told {
                if names.get(&name).is_some_and(|other| !other.is_same(&meant)) {
                    shared.insert(name.clone());
                }
                names.insert(name, meant);
            }
        }
        names.retain(|name, meant| !matches!(meant, Meant::Own(_)) && !shared.contains(name));
        self.errors.borrow_mut().extend(names.values().filter_map(|meant| table.misread(meant)));
        (names, shared)
    }

    fn given_by(&self, stmt: &py::Stmt) -> Option<py::Stmt> {
        let py::Stmt::ImportFrom(one) = stmt else { return None };
        let is_shared = |one: &py::Alias| {
            self.scopes.borrow().last().is_some_and(|scope| scope.shared.contains(bound(one)))
        };
        if !one.names.iter().any(is_shared) {
            return None;
        }
        let mut told = BTreeMap::new();
        match self.table {
            Some(table) => table.import_read(self.file, stmt, &mut told),
            None => told.extend(
                homes(stmt)
                    .into_iter()
                    .map(|(one, home)| (bound(one).to_owned(), Meant::Own(lifted_name(one, &home)))),
            ),
        }
        let owns = told.into_iter().map(|(name, meant)| {
            let meant = self.table.map_or(Some(meant.clone()), |table| table.settled(meant))?;
            let Meant::Own(own) = meant else { return None };
            Some((name, own))
        });
        let owns: Vec<(String, String)> = owns.collect::<Option<_>>()?;
        (!owns.is_empty()).then(|| nodes::given(&owns, stmt.range()))
    }

    fn visit_signature(&self, of: &mut py::Parameters) {
        let plain = of.posonlyargs.iter_mut().chain(&mut of.args).chain(&mut of.kwonlyargs);
        let plain = plain.map(|one| &mut one.parameter);
        let packed = of.vararg.iter_mut().chain(&mut of.kwarg).map(|one| &mut **one);
        for one in plain.chain(packed) {
            one.annotation.iter_mut().for_each(|of| self.visit_annotation(of));
        }
    }

    fn class(&self, one: &mut py::StmtClassDef) {
        one.decorator_list.iter_mut().for_each(|one| self.visit_decorator(one));
        self.renamed(&mut one.name);
        self.inside(Self::vars(one.type_params.as_deref()), false, || {
            one.type_params.iter_mut().for_each(|all| self.visit_type_params(all));
            one.arguments.iter_mut().for_each(|all| self.visit_arguments(all));
            self.inside(BTreeSet::new(), true, || {
                for stmt in &mut one.body {
                    let names = Bound::of(std::iter::once(&*stmt)).names;
                    self.visit_stmt(stmt);
                    let is_declared = stmt.as_ann_assign_stmt().is_some_and(|field| field.value.is_none());
                    if let Some(scope) = self.scopes.borrow_mut().last_mut().filter(|_| !is_declared) {
                        scope.names.extend(names);
                    }
                }
            });
        });
    }

    fn annotated(&self, one: &mut py::StmtAnnAssign, in_class: bool) {
        let is_alias = match &*one.annotation {
            py::Expr::Name(name) => name.id.as_str() == "TypeAlias",
            py::Expr::Attribute(of) => of.attr.as_str() == "TypeAlias",
            _ => false,
        };
        self.visit_annotation(&mut one.annotation);
        if !in_class {
            self.visit_expr(&mut one.target);
        }
        if let Some(value) = &mut one.value {
            if is_alias { self.visit_annotation(value) } else { self.visit_expr(value) }
        }
    }

    fn import(&self, names: &mut [py::Alias]) {
        for one in names.iter_mut().filter(|one| one.asname.is_some() || !one.name.contains('.')) {
            let bound = one.asname.as_ref().unwrap_or(&one.name).to_string();
            if let Some(own) = self.own(&bound).filter(|own| *own != bound) {
                one.asname = Some(py::Identifier::new(own, one.name.range));
            }
        }
    }

    fn walked(&self, expr: &mut py::Expr, first: Option<&mut py::Expr>, names: BTreeSet<String>) {
        first.into_iter().for_each(|first| self.visit_expr(first));
        self.inside(names, false, || walk_expr(self, expr));
    }

    fn comprehended(&self, expr: &mut py::Expr) -> bool {
        let all: &mut [py::Comprehension] = match expr {
            py::Expr::ListComp(one) => &mut one.generators,
            py::Expr::SetComp(one) => &mut one.generators,
            py::Expr::DictComp(one) => &mut one.generators,
            py::Expr::Generator(one) => &mut one.generators,
            _ => return false,
        };
        let names = targets(all);
        all.first_mut().into_iter().for_each(|one| self.visit_expr(&mut one.iter));
        self.walked(expr, None, names);
        true
    }

    fn resolved(&self, expr: &py::Expr) -> Option<(Meant, bool)> {
        match expr {
            py::Expr::Name(name) if self.in_class() && !name.ctx.is_load() => None,
            py::Expr::Name(name) => Some((self.meant(&name.id)?, false)),
            py::Expr::Attribute(of) => match self.resolved(&of.value)?.0 {
                Meant::Module(module) => Some((self.table?.part(&module, &of.attr)?, true)),
                _ => None,
            },
            _ => None,
        }
    }

    fn is_type_read(&self, expr: &py::Expr) -> bool {
        self.table.is_some_and(|table| table.is_type_read(self.file, expr))
    }

    fn is_gone(&self, stmt: &mut py::Stmt, is_outside: bool) -> bool {
        match self.table {
            Some(table) => !is_outside && !kept(table, self.file, stmt),
            None => self.gone.borrow().contains(&stmt.range()),
        }
    }

    fn global_named(&self, name: &mut py::Identifier) {
        let meant = self.table.and_then(|table| table.meant(self.file, name.as_str()));
        if let Some(Meant::Own(own)) = meant {
            name.id = Name::new(own);
        }
    }

    fn reaches(&self, name: &str) {
        let mut scopes = self.scopes.borrow_mut();
        if self.table.is_some_and(|table| table.is_value(name))
            && let Some(scope) = scopes.iter_mut().rev().find(|scope| !scope.is_class)
        {
            scope.reached.insert(name.to_owned());
        }
    }
}

impl Transformer for Scoped<'_> {
    fn visit_stmt(&self, stmt: &mut py::Stmt) {
        let (is_outside, in_class) = (self.scopes.borrow().is_empty(), self.in_class());
        let is_gone = |stmt: &mut py::Stmt| self.is_gone(stmt, is_outside).then(|| nodes::pass(stmt));
        if let Some(given) = self.given_by(stmt).or_else(|| is_gone(stmt)) {
            *stmt = given;
            return;
        }
        match stmt {
            py::Stmt::Assign(one) if is_outside && self.is_type_read(&one.value) => {
                one.targets.iter_mut().for_each(|one| self.visit_expr(one));
                self.visit_annotation(&mut one.value);
            }
            py::Stmt::AnnAssign(one) => self.annotated(one, in_class),
            py::Stmt::FunctionDef(one) => self.function(one),
            py::Stmt::ClassDef(one) => self.class(one),
            py::Stmt::Import(py::StmtImport { names, .. })
            | py::Stmt::ImportFrom(py::StmtImportFrom { names, .. }) => self.import(names),
            py::Stmt::Global(one) => one.names.iter_mut().for_each(|name| self.global_named(name)),
            _ => walk_stmt(self, stmt),
        }
    }

    fn visit_annotation(&self, expr: &mut py::Expr) {
        if let py::Expr::StringLiteral(text) = expr
            && let [part] = text.value.as_slice()
            && let Ok(parsed) = ruff_python_parser::parse_string_annotation(self.text, part)
        {
            *expr = parsed.into_expr();
        }
        if let py::Expr::Subscript(of) = expr {
            self.visit_expr(&mut of.value);
            let is_plain = of.value.as_name_expr().is_some_and(|name| name.id.ends_with("Literal"));
            if !is_plain {
                self.visit_annotation(&mut of.slice);
            }
            return;
        }
        match expr {
            py::Expr::Tuple(all) => all.elts.iter_mut().for_each(|one| self.visit_annotation(one)),
            py::Expr::List(all) => all.elts.iter_mut().for_each(|one| self.visit_annotation(one)),
            py::Expr::BinOp(one) => {
                self.visit_annotation(&mut one.left);
                self.visit_annotation(&mut one.right);
            }
            _ => self.visit_expr(expr),
        }
    }

    fn visit_expr(&self, expr: &mut py::Expr) {
        if self.comprehended(expr) {
            return;
        }
        if let py::Expr::Lambda(one) = expr {
            let names = one.parameters.as_ref().map_or_else(BTreeSet::new, |of| params(of));
            return self.walked(expr, None, names);
        }
        match self.resolved(expr) {
            Some((Meant::Own(own), is_part)) => {
                if is_part {
                    self.reaches(&own);
                }
                *expr = nodes::named(&own, expr);
            }
            Some((Meant::Nothing, _)) => *expr = nodes::nothing(expr),
            Some((Meant::Text(text), _)) => *expr = nodes::text(&text, expr),
            _ => walk_expr(self, expr),
        }
    }

    fn visit_except_handler(&self, one: &mut py::ExceptHandler) {
        let py::ExceptHandler::ExceptHandler(handler) = one;
        handler.name.iter_mut().for_each(|name| self.renamed(name));
        walk_except_handler(self, one);
    }

    fn visit_pattern(&self, pattern: &mut py::Pattern) {
        let name = match pattern {
            py::Pattern::MatchAs(one) => one.name.as_mut(),
            py::Pattern::MatchStar(one) => one.name.as_mut(),
            py::Pattern::MatchMapping(one) => one.rest.as_mut(),
            _ => None,
        };
        name.into_iter().for_each(|name| self.renamed(name));
        walk_pattern(self, pattern);
    }
}
