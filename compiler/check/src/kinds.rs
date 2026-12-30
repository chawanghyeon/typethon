use resolve::Bound;
use types::syntax::diagnostics::{Code, Span};
use types::syntax::{Binary, ExprId, ExprKind, Literal, Name};
use types::{FuncType, Mode, Type};

use crate::funcs::Scope;
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) fn contract(world: &mut World, scope: &Scope, id: ExprId) -> Checked<(Mode, Type)> {
    if let ExprKind::Subscript(of, inside) = &world.units[scope.unit].module.exprs[id].kind
        && let ExprKind::Name(name) = &world.units[scope.unit].module.exprs[*of].kind
    {
        let mode = match world.special(scope.unit, name).as_deref() {
            Some("inout") => Mode::Change,
            Some("own") => Mode::Keep,
            _ => return annotated(world, scope, id).map(|kind| (Mode::Read, kind)),
        };
        return annotated(world, scope, *inside).map(|kind| (mode, kind));
    }
    annotated(world, scope, id).map(|kind| (Mode::Read, kind))
}

pub(crate) fn result(world: &mut World, scope: &Scope, id: ExprId) -> Checked<(bool, Type)> {
    let exprs = &world.units[scope.unit].module.exprs;
    if let ExprKind::Subscript(of, inside) = &exprs[id].kind
        && let ExprKind::Name(name) = &exprs[*of].kind
        && world.special(scope.unit, name).as_deref() == Some("borrow")
    {
        return annotated(world, scope, *inside).map(|kind| (true, kind));
    }
    annotated(world, scope, id).map(|kind| (false, kind))
}

pub(crate) fn annotated(world: &mut World, scope: &Scope, id: ExprId) -> Checked<Type> {
    let expr = &world.units[scope.unit].module.exprs[id];
    match &expr.kind {
        ExprKind::Literal(Literal::None) => Ok(Type::None),
        ExprKind::Name(name) => named(world, scope, name, expr.span),
        ExprKind::Literal(Literal::Str(name)) => named(world, scope, name, expr.span),
        ExprKind::Binary(Binary::BitOr, left, right) => {
            let (left, right) = (annotated(world, scope, *left)?, annotated(world, scope, *right)?);
            Ok(Type::union([left, right]))
        }
        ExprKind::Subscript(of, inside) => match &world.units[scope.unit].module.exprs[*of].kind {
            ExprKind::Name(name) => form(world, scope, (name, id), *inside),
            _ => unknown_form(world, scope, id),
        },
        _ => unknown_form(world, scope, id),
    }
}

fn unknown_form(world: &mut World, scope: &Scope, id: ExprId) -> Checked<Type> {
    let text = format!("typethon does not have the type `{}` yet", world.text(scope.unit, id));
    let span = world.units[scope.unit].module.exprs[id].span;
    world.error(Code::InvalidTypeForm, span, text);
    Err(Failed)
}

fn named(world: &mut World, scope: &Scope, name: &Name, span: Span) -> Checked<Type> {
    if let Some((_, kind)) = scope.vars.iter().find(|(var, _)| var == name) {
        return Ok(kind.clone());
    }
    match world.bound(scope.unit, name) {
        Some((unit, Bound::Class(at))) => class(world, world.units[unit].classes + at, Vec::new(), span),
        Some((unit, Bound::Alias(id))) => annotated(world, &Scope { unit, ..Scope::default() }, id),
        Some((_, Bound::From(_, what))) => special(world, scope, &what, span),
        _ => Type::named(name).ok_or_else(|| {
            world.error(Code::InvalidTypeForm, span, format!("unknown type `{name}`"));
            Failed
        }),
    }
}

fn special(world: &mut World, scope: &Scope, what: &str, span: Span) -> Checked<Type> {
    match (what, &scope.own) {
        ("Self", Some(own)) => Ok(boxed(own)),
        ("NoReturn" | "Never", _) => Ok(Type::Never),
        _ => {
            world.error(Code::InvalidTypeForm, span, format!("typethon does not have the type `{what}` yet"));
            Err(Failed)
        }
    }
}

pub(crate) fn boxed(own: &Type) -> Type {
    match own {
        Type::Bare(id, name) => Type::Class(*id, name.clone()),
        other => other.clone(),
    }
}

fn class(world: &mut World, decl: usize, args: Vec<Type>, span: Span) -> Checked<Type> {
    let wanted = world.class_vars(decl).len();
    if args.len() == wanted {
        return Ok(world.class_type(decl, args));
    }
    let name = &world.class_decls[decl].decl.name;
    let text = if args.is_empty() {
        format!("`{name}` needs the types it holds: write `{name}[...]`")
    } else {
        format!("`{name}` takes {wanted} type argument(s), got {}", args.len())
    };
    world.error(Code::InvalidTypeForm, span, text);
    Err(Failed)
}

fn inner(world: &World, unit: usize, inside: ExprId) -> Vec<ExprId> {
    match &world.units[unit].module.exprs[inside].kind {
        ExprKind::Tuple(all) | ExprKind::List(all) => all.clone(),
        _ => vec![inside],
    }
}

fn all(world: &mut World, scope: &Scope, inside: ExprId) -> Checked<Vec<Type>> {
    inner(world, scope.unit, inside).into_iter().map(|id| annotated(world, scope, id)).collect()
}

fn form(world: &mut World, scope: &Scope, (name, id): (&Name, ExprId), inside: ExprId) -> Checked<Type> {
    let exprs = &world.units[scope.unit].module.exprs;
    let span = exprs[id].span;
    if &**name == "tuple" {
        return tuple(world, scope, inside);
    }
    if let Some(decl) = world.class_named(scope.unit, name) {
        let args = all(world, scope, inside)?;
        return class(world, decl, args, span);
    }
    let what = world.special(scope.unit, name).unwrap_or_else(|| name.clone());
    match &*what {
        "Raw" if scope.unit > 0 => Ok(Type::Raw(annotated(world, scope, inside)?.into())),
        "Optional" => Ok(Type::union([annotated(world, scope, inside)?, Type::None])),
        "Union" => Ok(Type::union(all(world, scope, inside)?)),
        "Final" | "ClassVar" => annotated(world, scope, inside),
        "Annotated" => {
            let first = inner(world, scope.unit, inside).first().copied().ok_or(Failed)?;
            annotated(world, scope, first)
        }
        "Callable" => callable(world, scope, inside),
        _ => unknown_form(world, scope, id),
    }
}

fn tuple(world: &mut World, scope: &Scope, inside: ExprId) -> Checked<Type> {
    let written = inner(world, scope.unit, inside);
    if let [of, dots] = written.as_slice()
        && matches!(world.units[scope.unit].module.exprs[*dots].kind, ExprKind::Ellipsis)
    {
        let of = annotated(world, scope, *of)?;
        let many = world.library_class("tuple").ok_or(Failed)?;
        return Ok(world.class_type(many, vec![of]));
    }
    Ok(Type::Tuple(all(world, scope, inside)?.into()))
}

fn callable(world: &mut World, scope: &Scope, inside: ExprId) -> Checked<Type> {
    let func = function_form(world, scope, inside)?;
    world.callable(func)
}

pub(crate) fn function_form(world: &mut World, scope: &Scope, inside: ExprId) -> Checked<FuncType> {
    let [params, result] = inner(world, scope.unit, inside)[..] else {
        unknown_form(world, scope, inside)?;
        return Err(Failed);
    };
    let mut given = Vec::new();
    for id in inner(world, scope.unit, params) {
        given.push(contract(world, scope, id)?);
    }
    let result = annotated(world, scope, result)?;
    Ok(FuncType { params: given, result })
}
