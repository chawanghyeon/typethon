use std::cell::{Cell, RefCell};
use std::collections::BTreeSet;

use ruff_python_ast as py;
use ruff_python_ast::visitor::transformer::{Transformer, walk_expr, walk_stmt};
use ruff_text_size::{Ranged, TextRange};

use super::nodes::{self, parts_of};
use super::shape::{self, Shape};
use super::signature::{Filling, with_types};

pub(super) struct Names {
    name: String,
    whole: String,
}

impl Names {
    pub(super) fn of(shown: &str, home: &str) -> Self {
        Self { name: shown.to_owned(), whole: format!("{home}{shown}") }
    }
}

pub(super) struct Filled<'a> {
    shape: &'a Shape,
    filling: &'a Filling,
    names: Names,
    specs: &'a BTreeSet<String>,
    packs: RefCell<Vec<(String, String)>>,
    is_open: Cell<bool>,
}

fn hidden(name: &str) -> String {
    format!("{name}$")
}

impl<'a> Filled<'a> {
    pub(super) fn new(
        shape: &'a Shape,
        filling: &'a Filling,
        names: Names,
        specs: &'a BTreeSet<String>,
    ) -> Self {
        Self { shape, filling, names, specs, packs: RefCell::default(), is_open: Cell::new(false) }
    }

    pub(super) fn is_open(&self) -> bool {
        self.is_open.get()
    }

    fn signature_filled(&self, def: &mut py::StmtFunctionDef) {
        shape::without_wraps(def);
        if let Some(vars) = &mut def.type_params {
            vars.type_params.retain(|one| {
                let name = one.name().as_str();
                !self.specs.contains(name) && !self.filling.types.contains_key(name)
            });
        }
        def.type_params.take_if(|vars| vars.type_params.is_empty());
        let Some(pack) = shape::packed(&def.parameters, self.specs) else { return };
        let params = &mut def.parameters;
        (params.vararg, params.kwarg) = (None, None);
        let made = |one: &super::signature::Given| {
            nodes::param(&hidden(&one.name), Some(one.of.clone()), one.of.range())
        };
        params.args.extend(self.filling.rest.iter().map(made));
        self.packs.borrow_mut().push(pack);
    }

    fn callable_filled(&self, expr: &mut py::Expr) {
        let Some((leading, gives)) = shape::taken(expr, self.specs) else { return };
        let (range, types) = (expr.range(), &self.filling.types);
        let first = leading.into_iter().map(|one| with_types(one.clone(), types));
        let takes = first.chain(self.filling.rest.iter().map(|one| one.of.clone())).collect();
        let gives = with_types(gives.clone(), types);
        let made = nodes::subscript("Callable", vec![nodes::list(takes, range), gives], range);
        let own = parts_of(expr, &["own"]).is_some();
        *expr = if own { nodes::subscript("own", vec![made], range) } else { made };
    }

    fn call_filled(&self, call: &mut py::ExprCall) {
        let given = &mut call.arguments;
        let Some(py::Expr::Starred(last)) = given.args.last() else { return };
        let Some(pack) = last.value.as_name_expr() else { return };
        let packs = self.packs.borrow();
        let Some((_, named)) = packs.iter().find(|(rest, _)| *rest == pack.id.as_str()) else { return };
        let is_it = |one: &py::Keyword| {
            one.arg.is_none() && one.value.as_name_expr().is_some_and(|name| name.id.as_str() == named)
        };
        if given.keywords.len() != 1 || !given.keywords.iter().all(is_it) {
            return;
        }
        let range: TextRange = last.range;
        given.keywords.clear();
        given.args.pop();
        let names = self.filling.rest.iter().map(|one| nodes::name(&hidden(&one.name), range));
        given.args.extend(names);
    }

    fn told(&self, expr: &py::Expr) -> Option<py::Expr> {
        let of = expr.as_attribute_expr()?;
        let name = of.value.as_name_expr()?;
        if name.id.as_str() != self.shape.function {
            return None;
        }
        match of.attr.as_str() {
            "__name__" => Some(nodes::text(&self.names.name, of.range)),
            "__qualname__" => Some(nodes::text(&self.names.whole, of.range)),
            _ => None,
        }
    }
}

impl Transformer for Filled<'_> {
    fn visit_stmt(&self, stmt: &mut py::Stmt) {
        if let py::Stmt::FunctionDef(def) = stmt {
            self.signature_filled(def);
        }
        walk_stmt(self, stmt);
    }

    fn visit_expr(&self, expr: &mut py::Expr) {
        if let Some(text) = self.told(expr) {
            *expr = text;
            return;
        }
        self.callable_filled(expr);
        match expr {
            py::Expr::Call(call) => self.call_filled(call),
            py::Expr::Name(name) => {
                let packs = self.packs.borrow();
                let is_pack = packs.iter().any(|(one, other)| [one, other].contains(&&name.id.to_string()));
                self.is_open.set(self.is_open.get() || is_pack || self.specs.contains(name.id.as_str()));
                if let Some(of) = self.filling.types.get(name.id.as_str()) {
                    *expr = of.clone();
                }
                return;
            }
            _ => {}
        }
        walk_expr(self, expr);
    }
}
