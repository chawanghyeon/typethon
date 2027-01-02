use std::collections::BTreeSet;

use ruff_python_ast as py;

use super::nodes::{last_word, parts_of};

pub(super) struct Shape {
    pub(super) function: String,
    pub(super) leading: Vec<py::Expr>,
    pub(super) takes: py::Expr,
    pub(super) gives: py::Expr,
    pub(super) before: Vec<py::ParameterWithDefault>,
    pub(super) wrapper: String,
    pub(super) keeps_name: bool,
}

pub(super) fn spec_named(stmt: &py::Stmt) -> Option<String> {
    let py::Stmt::Assign(one) = stmt else { return None };
    let (target, call) = (one.targets.first()?.as_name_expr()?, one.value.as_call_expr()?);
    (last_word(&call.func) == Some("ParamSpec")).then(|| target.id.to_string())
}

pub(super) fn own_specs(def: &py::StmtFunctionDef) -> Vec<String> {
    let vars = def.type_params.iter().flat_map(|all| &all.type_params);
    vars.filter_map(|one| one.as_param_spec().map(|spec| spec.name.to_string())).collect()
}

pub(super) fn kept(of: &py::Expr) -> &py::Expr {
    parts_of(of, &["own", "borrow"]).and_then(|parts| parts.first().copied()).unwrap_or(of)
}

fn is_spec(of: &py::Expr, specs: &BTreeSet<String>) -> bool {
    of.as_name_expr().is_some_and(|name| specs.contains(name.id.as_str()))
}

pub(super) fn taken<'e>(
    of: &'e py::Expr,
    specs: &BTreeSet<String>,
) -> Option<(Vec<&'e py::Expr>, &'e py::Expr)> {
    let parts = parts_of(kept(of), &["Callable"])?;
    let [takes, gives] = parts[..] else { return None };
    if is_spec(takes, specs) {
        return Some((Vec::new(), gives));
    }
    let mut leading = parts_of(takes, &["Concatenate"])?;
    let last = leading.pop()?;
    is_spec(last, specs).then_some((leading, gives))
}

pub(super) fn packed(params: &py::Parameters, specs: &BTreeSet<String>) -> Option<(String, String)> {
    let of = |one: &Option<Box<py::Parameter>>, word: &str| {
        let one = one.as_ref()?;
        let annotation = one.annotation.as_ref()?.as_attribute_expr()?;
        (annotation.attr.as_str() == word && is_spec(&annotation.value, specs)).then(|| one.name.to_string())
    };
    Some((of(&params.vararg, "args")?, of(&params.kwarg, "kwargs")?))
}

fn is_wraps(one: &py::Decorator) -> bool {
    last_word(&one.expression) == Some("wraps")
}

pub(super) fn without_wraps(def: &mut py::StmtFunctionDef) {
    def.decorator_list.retain(|one| !is_wraps(one));
}

fn inner(def: &py::StmtFunctionDef) -> impl Iterator<Item = &py::StmtFunctionDef> {
    def.body.iter().filter_map(|stmt| stmt.as_function_def_stmt())
}

impl Shape {
    pub(super) fn of(def: &py::StmtFunctionDef, specs: &BTreeSet<String>) -> Option<Self> {
        let first = def.parameters.args.first().and_then(|one| {
            let annotation = one.parameter.annotation.as_ref()?;
            Some((one.parameter.name.to_string(), taken(annotation, specs)?))
        });
        let Some((function, (leading, takes))) = first else {
            return inner(def).find_map(|one| Self::of(one, specs));
        };
        let gives = match def.returns.as_ref().and_then(|one| taken(one, specs)) {
            Some((_, gives)) => gives.clone(),
            None => return None,
        };
        let wrapper = inner(def).find(|one| packed(&one.parameters, specs).is_some());
        let before = wrapper.map(|one| {
            let params = &one.parameters;
            params.posonlyargs.iter().chain(&params.args).cloned().collect()
        });
        Some(Self {
            function,
            leading: leading.into_iter().cloned().collect(),
            takes: takes.clone(),
            gives,
            before: before.unwrap_or_default(),
            keeps_name: wrapper.is_none_or(|one| one.decorator_list.iter().any(is_wraps)),
            wrapper: wrapper.map_or_else(|| function_name(def), |one| one.name.to_string()),
        })
    }
}

fn function_name(def: &py::StmtFunctionDef) -> String {
    def.name.to_string()
}
