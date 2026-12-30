use resolve::{Folded, fold};
use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind, Literal, Name};
use types::{ParamType, Type};

use crate::evidence;
use crate::world::World;
use crate::{Checked, Failed};

const DEFAULT: &str =
    "a default value is built from literals, operators, tuples and earlier module constants";

pub(crate) fn literal_type(value: &Literal) -> Type {
    match value {
        Literal::None => Type::None,
        Literal::Bool(_) => Type::Bool,
        Literal::Int(_) | Literal::HugeInt => Type::Int,
        Literal::Float(_) => Type::Float,
        Literal::Str(_) => Type::Str,
    }
}

pub(crate) fn as_float(world: &World, unit: usize, id: ast::ExprId) -> Option<Fix> {
    let expr = &world.units[unit].module.exprs[id];
    let ExprKind::Literal(Literal::Int(n)) = &expr.kind else {
        return None;
    };
    let text = format!("{n}.0");
    Some(Fix::unsafe_one(format!("make it a float: `{text}`"), vec![Edit { span: expr.span, text }]))
}

fn mismatch(world: &mut World, unit: usize, id: ast::ExprId, what: (&Name, &Type, &Type)) {
    let (name, wanted, got) = what;
    let span = world.units[unit].module.exprs[id].span;
    let text = format!("cannot assign {got} to `{name}` of type {wanted}");
    let mut found = Diagnostic::new(Code::InvalidAssignment, span, text);
    found.fix = if *wanted == Type::Float { as_float(world, unit, id) } else { None };
    world.errors.push(found);
}

pub(crate) fn constants(world: &mut World) {
    for unit in 0..world.units.len() {
        let mut written = Vec::new();
        for constant in &world.units[unit].found.constants {
            if let Some(annotation) = constant.annotation {
                written.push((
                    constant.name.clone(),
                    annotation,
                    constant.written,
                    literal_type(&constant.value),
                ));
            }
        }
        for (name, annotation, value, got) in written {
            if let Ok(wanted) = annotated(world, unit, annotation)
                && wanted != got
            {
                mismatch(world, unit, value, (&name, &wanted, &got));
            }
        }
    }
}

pub(crate) fn annotated(world: &mut World, unit: usize, id: ast::ExprId) -> Checked<Type> {
    let expr = &world.units[unit].module.exprs[id];
    let span = expr.span;
    match &expr.kind {
        ExprKind::Literal(Literal::None) => Ok(Type::None),
        ExprKind::Name(name) => Type::named(name).ok_or_else(|| {
            world.error(Code::InvalidTypeForm, span, format!("unknown type `{name}`"));
            Failed
        }),
        _ => {
            let text = format!("typethon does not have the type `{}` yet", world.text(unit, id));
            world.error(Code::InvalidTypeForm, span, text);
            Err(Failed)
        }
    }
}

pub(crate) fn collect(world: &mut World, at: usize) {
    let func = &world.funcs[at];
    let unit = func.unit;
    let Some(decl) = func.decl else {
        return;
    };
    let result = decl.result.map(|id| annotated(world, unit, id));
    let mut params = Vec::new();
    for (index, param) in decl.params.iter().enumerate() {
        let twice = decl.params[..index].iter().any(|p| p.name == param.name);
        if twice {
            let text = format!("duplicate argument '{}' in function definition", param.name);
            world.error(Code::InvalidSyntax, param.span, text);
        }
        params.push(if twice { Err(Failed) } else { parameter(world, (at, index), param) });
    }
    let func = &mut world.funcs[at];
    func.params = params.into_iter().collect::<Checked<Vec<ParamType>>>().ok();
    func.result = result.map(|r| r.unwrap_or(Type::Unknown));
}

fn parameter(world: &mut World, at: (usize, usize), param: &ast::Param) -> Checked<ParamType> {
    let unit = world.funcs[at.0].unit;
    let kind = param.annotation.map(|id| annotated(world, unit, id));
    let default = param.default.map(|id| default_of(world, unit, id));
    let default = default.transpose()?;
    if let (None, Some(value)) = (&kind, &default) {
        world.funcs[at.0].passed[at.1].push(literal_type(value));
    }
    let kind = kind.unwrap_or(Err(Failed))?;
    if let (Some(id), Some(value)) = (param.default, &default)
        && literal_type(value) != kind
    {
        mismatch(world, unit, id, (&param.name, &kind, &literal_type(value)));
    }
    Ok(ParamType { name: param.name.clone(), kind, passing: param.passing, default })
}

fn default_of(world: &mut World, unit: usize, id: ast::ExprId) -> Checked<Literal> {
    let of = &world.units[unit];
    let exprs = &of.module.exprs;
    let before = exprs[id].span.start;
    let earlier = |name: &str| {
        let at = of.found.constant(name)?;
        let constant = &of.found.constants[at];
        let stands_before = exprs[constant.written].span.start < before;
        (stands_before && !constant.changes).then(|| constant.value.clone())
    };
    fold(&Folded { exprs, names: &earlier, allowed: DEFAULT }, id).map_err(|error| {
        world.errors.push(error);
        Failed
    })
}

pub(crate) fn missing(world: &mut World, own: usize) {
    for at in 0..own {
        let Some(decl) = world.funcs[at].decl else {
            continue;
        };
        let open = decl.params.iter().any(|p| p.annotation.is_none());
        for (index, param) in decl.params.iter().enumerate() {
            if param.annotation.is_none() {
                let fix = evidence::for_param(world, at, index);
                let text = format!("parameter `{}` needs a type annotation", param.name);
                world.error_with(Code::MissingAnnotation, param.span, text, fix);
            }
        }
        let shown = if open { evidence::shown_result(world, at) } else { asked_result(world, at) };
        if let (None, Some(result)) = (decl.result, shown) {
            let span = world.funcs[at].span;
            let text = format!("function `{}` needs a return annotation", decl.name);
            world.error_with(Code::MissingAnnotation, span, text, result_fix(decl.signature_end, &result));
        }
    }
}

fn asked_result(world: &World, at: usize) -> Option<Type> {
    let func = &world.funcs[at];
    let result = func.result.clone().filter(|r| *r != Type::Unknown)?;
    let is_main = &*func.name == "main" && result != Type::None;
    (is_main || !world.input.is_program).then_some(result)
}

pub(crate) fn result_fix(after: Span, result: &Type) -> Fix {
    let edit = Edit { span: after, text: format!(" -> {result}") };
    Fix::safe(format!("write the type it returns: `-> {result}`"), vec![edit])
}
