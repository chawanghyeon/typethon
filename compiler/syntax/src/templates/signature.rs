use std::collections::BTreeMap;

use ruff_python_ast as py;
use ruff_python_ast::name::Name;
use ruff_python_ast::visitor::transformer::{Transformer, walk_expr};
use ruff_text_size::{Ranged, TextRange};

use super::nodes::{self, parts_of};
use super::shape::Shape;

const LATER: [&str; 2] = ["Awaitable", "Coroutine"];

pub(super) type Types = BTreeMap<String, py::Expr>;

pub(super) struct Given {
    pub(super) name: String,
    pub(super) of: py::Expr,
}

pub(super) struct Signature {
    all: Vec<Given>,
    result: Option<py::Expr>,
    is_async: bool,
}

pub(super) struct Filling {
    pub(super) rest: Vec<Given>,
    pub(super) types: Types,
    first: Vec<py::ParameterWithDefault>,
    result: Option<py::Expr>,
    is_later: bool,
    skipped: usize,
}

struct Named<'t>(&'t Types);

impl Transformer for Named<'_> {
    fn visit_expr(&self, expr: &mut py::Expr) {
        match expr.as_name_expr().and_then(|name| self.0.get(name.id.as_str())) {
            Some(of) => *expr = of.clone(),
            None => walk_expr(self, expr),
        }
    }
}

pub(super) fn with_types(mut of: py::Expr, types: &Types) -> py::Expr {
    Named(types).visit_expr(&mut of);
    of
}

fn matched(pattern: &py::Expr, given: &py::Expr, types: &mut Types) {
    if let py::Expr::Name(name) = pattern {
        types.entry(name.id.to_string()).or_insert_with(|| given.clone());
    }
    let (py::Expr::Subscript(pattern), py::Expr::Subscript(given)) = (pattern, given) else { return };
    match (&*pattern.slice, &*given.slice) {
        (py::Expr::Tuple(one), py::Expr::Tuple(other)) => {
            one.elts.iter().zip(&other.elts).for_each(|(one, other)| matched(one, other, types));
        }
        (one, other) => matched(one, other, types),
    }
}

fn later(of: &py::Expr) -> Option<&py::Expr> {
    parts_of(of, &LATER)?.last().copied()
}

fn own_class(of: &py::Expr, class: Option<&str>) -> py::Expr {
    let own = class.map(|class| ("Self".to_owned(), nodes::name(class, of.range())));
    with_types(of.clone(), &own.into_iter().collect())
}

fn packed(one: &py::Parameter, (many, before, after): (&str, Option<&str>, bool)) -> Option<Given> {
    let range = one.range;
    let of = one.annotation.as_deref()?;
    let owned = parts_of(of, &["own"]).and_then(|parts| parts.first().copied());
    let mut parts: Vec<py::Expr> = before.iter().map(|word| nodes::name(word, range)).collect();
    parts.push(owned.unwrap_or(of).clone());
    parts.extend(after.then(|| nodes::dots(range)));
    let whole = nodes::subscript(many, parts, range);
    let of = if owned.is_some() { nodes::subscript("own", vec![whole], range) } else { whole };
    Some(Given { name: one.name.to_string(), of })
}

fn every(params: &py::Parameters) -> impl Iterator<Item = &py::ParameterWithDefault> {
    params.posonlyargs.iter().chain(&params.args).chain(&params.kwonlyargs)
}

impl Signature {
    pub(super) fn of(def: &py::StmtFunctionDef, class: Option<&str>) -> Option<Self> {
        let mut all = Vec::new();
        for (at, one) in every(&def.parameters).enumerate() {
            let one = &one.parameter;
            let own = class.filter(|_| at == 0 && &*one.name == "self");
            let of = match (&one.annotation, own) {
                (Some(of), _) => own_class(of, class),
                (None, Some(class)) => nodes::name(class, one.range),
                _ => return None,
            };
            all.push(Given { name: one.name.to_string(), of });
        }
        let params = &def.parameters;
        let rest = params.vararg.iter().map(|one| packed(one, ("tuple", None, true)));
        let named = params.kwarg.iter().map(|one| packed(one, ("dict", Some("str"), false)));
        let more: Option<Vec<Given>> = rest.chain(named).collect();
        all.extend(more?);
        let result = def.returns.as_ref().map(|of| own_class(of, class));
        def.type_params.is_none().then_some(Self { all, result, is_async: def.is_async })
    }

    pub(super) fn bound(&self, shape: &Shape) -> Option<Filling> {
        let mut types = Types::new();
        let (first, rest) = self.all.split_at_checked(shape.leading.len())?;
        for (pattern, given) in shape.leading.iter().zip(first) {
            matched(pattern, &given.of, &mut types);
        }
        if let Some(result) = &self.result {
            let inside = later(&shape.takes).filter(|_| self.is_async);
            matched(inside.unwrap_or(&shape.takes), result, &mut types);
        }
        let gives = with_types(shape.gives.clone(), &types);
        let inside = later(&gives).cloned();
        Some(Filling {
            rest: rest.iter().map(|one| Given { name: one.name.clone(), of: one.of.clone() }).collect(),
            first: shape.before.clone(),
            is_later: inside.is_some(),
            result: inside.or(Some(gives)).filter(|_| self.result.is_some()),
            skipped: first.len(),
            types,
        })
    }

    pub(super) fn flat(&self, def: &py::StmtFunctionDef, name: &str) -> py::StmtFunctionDef {
        let mut made = def.clone();
        made.name.id = Name::new(name);
        let range = def.parameters.range;
        let mut args = Vec::new();
        for one in every(&def.parameters) {
            args.push(py::ParameterWithDefault { default: None, ..one.clone() });
        }
        for one in self.all.iter().skip(args.len()) {
            args.push(nodes::param(&one.name, Some(one.of.clone()), one.of.range()));
        }
        made.parameters =
            Box::new(py::Parameters { range, args: args.into_iter().collect(), ..py::Parameters::default() });
        made
    }

    pub(super) fn outside(
        &self,
        def: &py::StmtFunctionDef,
        (above, value): (Vec<py::Decorator>, &str),
        filling: &Filling,
    ) -> py::StmtFunctionDef {
        let mut made = def.clone();
        made.decorator_list = above.into_iter().collect();
        let range: TextRange = def.name.range;
        let params = &mut made.parameters;
        let mut skipped = filling.skipped;
        for list in [&mut params.posonlyargs, &mut params.args] {
            let count = skipped.min(list.len());
            list.drain(..count);
            skipped -= count;
        }
        let first = filling.first.iter().map(|one| {
            let mut one = one.clone();
            let of = one.parameter.annotation.take();
            one.parameter.annotation = of.map(|of| Box::new(with_types(*of, &filling.types)));
            one
        });
        let list = if params.posonlyargs.is_empty() { &mut params.args } else { &mut params.posonlyargs };
        let names = filling.first.iter().map(|one| one.parameter.name.as_str());
        let given = names.chain(filling.rest.iter().map(|one| one.name.as_str()));
        let args = given.map(|name| nodes::name(name, range)).collect();
        *list = first.chain(std::mem::take(list)).collect();
        let call = nodes::call(nodes::name(value, range), args, range);
        let call = if filling.is_later { nodes::awaited(call, range) } else { call };
        let is_none = filling.result.as_ref().is_some_and(py::Expr::is_none_literal_expr);
        let last = if is_none { nodes::done(call, range) } else { nodes::returned(call, range) };
        let doc = def.body.first().filter(|stmt| is_text(stmt)).cloned();
        made.body = doc.into_iter().chain([last]).collect();
        made.returns = filling.result.clone().map(Box::new);
        made.is_async = filling.is_later;
        made
    }
}

fn is_text(stmt: &py::Stmt) -> bool {
    stmt.as_expr_stmt().is_some_and(|one| one.value.is_string_literal_expr())
}
