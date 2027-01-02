use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{Binary, ExprId, ExprKind, Literal, Name};
use types::{FuncType, Mode, Type};

use crate::func::funcs::Scope;
use crate::kind::refined::{literal_form, new_type};
use crate::name::names::classes;
use crate::world::World;
use crate::{Checked, Failed};

const MISPLACED: [(&str, &str); 3] = [
    ("borrow", "`borrow[...]` is written around the whole result of a function, and nowhere else"),
    ("inout", "`inout[...]` is written around the whole type of a parameter, and nowhere else"),
    ("own", "`own[...]` is written around the whole type of a parameter, and nowhere else"),
];

pub(crate) fn stands_as(what: &str) -> Option<&'static str> {
    match what {
        "Iterable" | "Sequence" | "Collection" => Some("list"),
        "Mapping" => Some("dict"),
        _ => None,
    }
}

pub fn contract(world: &mut World, scope: &Scope, id: ExprId) -> Checked<(Mode, Type)> {
    if let ExprKind::Subscript(of, inside) = &world.units[scope.unit].module.exprs[id].kind
        && let ExprKind::Name(name) = &world.units[scope.unit].module.exprs[*of].kind
    {
        let mode = match world.special(scope.unit, name).as_deref() {
            Some("inout") => Mode::Change,
            Some("own") => Mode::Keep,
            Some(what) if let Some(name) = stands_as(what) => {
                let args = all(world, scope, *inside)?;
                let decl = world.library_class(name).ok_or(Failed)?;
                let span = world.units[scope.unit].module.exprs[id].span;
                return class(world, scope.unit, (decl, args), span).map(|kind| (Mode::Read, kind));
            }
            _ => return annotated(world, scope, id).map(|kind| (Mode::Read, kind)),
        };
        return annotated(world, scope, *inside).map(|kind| (mode, kind));
    }
    annotated(world, scope, id).map(|kind| (Mode::Read, kind))
}

impl World<'_> {
    pub fn takes_items(&self, unit: usize, annotation: Option<ExprId>) -> bool {
        self.form_of(unit, annotation).is_some_and(|what| stands_as(&what) == Some("list"))
    }

    pub fn takes_order(&self, unit: usize, annotation: Option<ExprId>) -> bool {
        self.form_of(unit, annotation).is_some_and(|what| &*what == "Sequence")
    }

    pub fn takes_steps(&self, unit: usize, annotation: Option<ExprId>) -> bool {
        self.form_of(unit, annotation).is_some_and(|what| &*what == "Iterable")
    }

    fn form_of(&self, unit: usize, annotation: Option<ExprId>) -> Option<Name> {
        let exprs = &self.units[unit].module.exprs;
        let ExprKind::Subscript(of, _) = &exprs[annotation?].kind else {
            return None;
        };
        self.special(unit, exprs[*of].name()?)
    }
}

pub fn result(world: &mut World, scope: &Scope, id: ExprId) -> Checked<(bool, Type)> {
    let exprs = &world.units[scope.unit].module.exprs;
    if let ExprKind::Subscript(of, inside) = &exprs[id].kind
        && let ExprKind::Name(name) = &exprs[*of].kind
        && world.special(scope.unit, name).as_deref() == Some("borrow")
    {
        return annotated(world, scope, *inside).map(|kind| (true, kind));
    }
    if let Some(kind) = iterator(world, scope, id) {
        return kind.map(|kind| (false, kind));
    }
    annotated(world, scope, id).map(|kind| (false, kind))
}

pub fn iterator(world: &mut World, scope: &Scope, id: ExprId) -> Option<Checked<Type>> {
    let exprs = &world.units[scope.unit].module.exprs;
    let ExprKind::Subscript(of, inside) = &exprs[id].kind else {
        return None;
    };
    let ExprKind::Name(name) = &exprs[*of].kind else {
        return None;
    };
    let known = ["Iterator", "Generator", "AsyncIterator", "AsyncGenerator", "AsyncIterable"];
    let what = world.special(scope.unit, name).filter(|what| known.contains(&&**what))?;
    Some(all(world, scope, *inside).and_then(|args| match (&*what, args.as_slice()) {
        ("Iterator", [gives]) | ("Generator", [gives] | [gives, Type::None]) => {
            world.iterator(gives.clone(), Type::None)
        }
        ("Generator", [gives, Type::None, result]) => world.iterator(gives.clone(), result.clone()),
        ("AsyncGenerator", [gives] | [gives, Type::None]) | ("AsyncIterator" | "AsyncIterable", [gives]) => {
            world.async_iterator(gives.clone())
        }
        ("Generator", [_, _, _]) => {
            let span = world.units[scope.unit].module.exprs[id].span;
            world.error(Code::InvalidTypeForm, span, "a generator here takes nothing through `send`");
            Err(Failed)
        }
        _ => unknown_form(world, scope, id),
    }))
}

pub fn annotated(world: &mut World, scope: &Scope, id: ExprId) -> Checked<Type> {
    let span = world.units[scope.unit].module.exprs[id].span;
    world.asked_at(span, |world| kind_written(world, scope, id))
}

fn kind_written(world: &mut World, scope: &Scope, id: ExprId) -> Checked<Type> {
    let expr = &world.units[scope.unit].module.exprs[id];
    match &expr.kind {
        ExprKind::Literal(Literal::None) => Ok(Type::None),
        ExprKind::Name(name) | ExprKind::Literal(Literal::Str(name)) => named(world, scope, name, expr.span),
        ExprKind::Binary(Binary::BitOr, left, right) => {
            let (left, right) = (annotated(world, scope, *left)?, annotated(world, scope, *right)?);
            let whole = world.one_of([left, right]);
            world.no_protocol_beside(&whole, expr.span)?;
            Ok(whole)
        }
        ExprKind::Call(call) => new_type(world, scope, call, expr.span),
        ExprKind::Subscript(of, inside) => match &world.units[scope.unit].module.exprs[*of].kind {
            ExprKind::Name(name) => form(world, scope, (name, id), *inside),
            _ => {
                let decl = member_class(world, scope.unit, *of);
                let args = decl.map(|_| all(world, scope, *inside)).transpose()?;
                member_type(world, scope, id, decl.zip(args))
            }
        },
        _ => {
            if let Some((unit, name, written)) = member_alias(world, scope.unit, id) {
                return world.alias(unit, &name, written);
            }
            let decl = member_class(world, scope.unit, id);
            member_type(world, scope, id, decl.zip(Some(Vec::new())))
        }
    }
}

fn member_type(
    world: &mut World,
    scope: &Scope,
    id: ExprId,
    found: Option<(usize, Vec<Type>)>,
) -> Checked<Type> {
    let span = world.units[scope.unit].module.exprs[id].span;
    match found {
        Some((decl, args)) => class(world, scope.unit, (decl, args), span),
        None => unknown_form(world, scope, id),
    }
}

fn member_alias(world: &World, unit: usize, id: ExprId) -> Option<(usize, Name, ExprId)> {
    let ExprKind::Attribute(of, name) = &world.units[unit].module.exprs[id].kind else {
        return None;
    };
    match world.member(world.module_at(unit, *of)?, name)? {
        (unit, Bound::Alias(written)) => Some((unit, name.clone(), written)),
        _ => None,
    }
}

fn member_class(world: &World, unit: usize, id: ExprId) -> Option<usize> {
    let exprs = &world.units[unit].module.exprs;
    let ExprKind::Attribute(of, name) = &exprs[id].kind else {
        return None;
    };
    match world.member(world.module_at(unit, *of)?, name)? {
        (unit, Bound::Class(at)) => Some(world.units[unit].classes + at),
        _ => None,
    }
}

fn no_type_here(world: &World, unit: usize, name: &Name) -> Option<(Code, String)> {
    let what = world.special(unit, name);
    if let Some((_, text)) = MISPLACED.iter().find(|(word, _)| what.as_deref() == Some(*word)) {
        return Some((Code::InvalidTypeForm, (*text).to_owned()));
    }
    let hides = matches!(world.bound(unit, name), Some((0, Bound::Function(_) | Bound::Value(_))));
    hides.then(|| {
        let text =
            format!("`{name}` is a function or a value of this file here, and not the type of that name");
        (Code::NameConflict, text)
    })
}

fn unknown_form(world: &mut World, scope: &Scope, id: ExprId) -> Checked<Type> {
    let exprs = &world.units[scope.unit].module.exprs;
    let named = match &exprs[id].kind {
        ExprKind::Subscript(of, _) => exprs[*of].name(),
        _ => exprs[id].name(),
    };
    if named.is_some_and(|name| world.is_lacked(scope.unit, name)) {
        return Err(Failed);
    }
    let member = match &exprs[id].kind {
        ExprKind::Subscript(of, _) => *of,
        _ => id,
    };
    let form = exprs[member].name().map(|name| (name, exprs[member].span));
    if scope.in_program()
        && (world.older_member(scope.unit, member)
            || form.is_some_and(|(name, span)| world.absent(name, span)))
    {
        return Err(Failed);
    }
    let span = world.units[scope.unit].module.exprs[id].span;
    if let Some((name, at)) = form
        && let Some((code, text)) = no_type_here(world, scope.unit, name)
    {
        let fix = Fix::help("leave it out, or rename what hides the type");
        world.error_with(code, if code == Code::NameConflict { at } else { span }, text, fix);
        return Err(Failed);
    }
    let text = format!("typethon does not have the type `{}` yet", world.text(scope.unit, id));
    world.error(Code::InvalidTypeForm, span, text);
    Err(Failed)
}

fn named(world: &mut World, scope: &Scope, name: &Name, span: Span) -> Checked<Type> {
    if let Some((_, kind)) = scope.vars.iter().find(|(var, _)| var == name) {
        return Ok(kind.clone());
    }
    match world.bound(scope.unit, name) {
        Some((unit, Bound::Class(at))) => {
            class(world, scope.unit, (world.units[unit].classes + at, Vec::new()), span)
        }
        Some((unit, Bound::Alias(id))) => world.alias(unit, name, id),
        Some((_, Bound::From(..))) if world.is_lacked(scope.unit, name) => Err(Failed),
        Some((_, Bound::From(_, what))) => special(world, scope, &what, span),
        _ => Type::named(name).ok_or_else(|| {
            if world.is_lacked(scope.unit, name) || (scope.in_program() && world.absent(name, span)) {
                return Failed;
            }
            world.unknown_type(name, span);
            Failed
        }),
    }
}

fn special(world: &mut World, scope: &Scope, what: &str, span: Span) -> Checked<Type> {
    match (what, &scope.own) {
        ("Self", Some(own)) => Ok(boxed(own)),
        ("NoReturn" | "Never", _) => Ok(Type::Never),
        ("Any", _) => world.any_type(),
        ("TextIO" | "BinaryIO", _) => {
            let decl = world.library_class(what).ok_or(Failed)?;
            Ok(world.class_type(decl, Vec::new()))
        }
        ("Final", _) => {
            let text = "`Final` marks a constant of the module or of a class, and not a variable or a field";
            world.error_with(Code::InvalidTypeForm, span, text, Fix::help("leave it out, or write its type"));
            Err(Failed)
        }
        _ => {
            world.error(Code::InvalidTypeForm, span, format!("typethon does not have the type `{what}` yet"));
            Err(Failed)
        }
    }
}

pub fn boxed(own: &Type) -> Type {
    match own {
        Type::Bare(id, name) => Type::Class(*id, name.clone()),
        other => other.clone(),
    }
}

impl World<'_> {
    pub fn filled_in(&mut self, decl: usize, args: Vec<Type>) -> Checked<Vec<Type>> {
        let first = args.iter().position(Type::is_unknown).unwrap_or(args.len());
        let has_all = self.class_decls[decl].decl.vars.iter().skip(first).all(|var| var.default.is_some());
        let usual = if has_all { with_defaults(self, decl, args[..first].to_vec())? } else { args.clone() };
        let pairs = args.into_iter().zip(usual);
        Ok(pairs.map(|(told, usual)| if told.is_unknown() { usual } else { told }).collect())
    }
}

fn with_defaults(world: &mut World, decl: usize, mut args: Vec<Type>) -> Checked<Vec<Type>> {
    let class = &world.class_decls[decl];
    let scope = Scope { unit: class.unit, vars: Vec::new(), own: None };
    let left: Option<Vec<ExprId>> = class.decl.vars.iter().skip(args.len()).map(|var| var.default).collect();
    for default in left.unwrap_or_default() {
        args.push(annotated(world, &scope, default)?);
    }
    Ok(args)
}

fn class(world: &mut World, unit: usize, (decl, args): (usize, Vec<Type>), span: Span) -> Checked<Type> {
    let wanted = world.class_vars(decl).len();
    let args = with_defaults(world, decl, args)?;
    if args.len() == wanted {
        world.endless_class(decl, span)?;
        world.class_within_bounds(decl, &args, span)?;
        return Ok(world.class_type(decl, args));
    }
    let name = &world.class_decls[decl].decl.name;
    let is_loose = ["list", "dict"].contains(&&**name) && !world.class_decls[decl].in_program();
    if args.is_empty() && is_loose && world.special(unit, "Any").is_some() {
        let name = name.clone();
        return world.holds_any(&name);
    }
    let text = if args.is_empty() {
        format!("`{name}` needs the types it holds: write `{name}[...]`")
    } else {
        format!("`{name}` takes {wanted} type argument(s), got {}", args.len())
    };
    world.error(Code::InvalidTypeForm, span, text);
    Err(Failed)
}

pub fn inner(world: &World, unit: usize, inside: ExprId) -> Vec<ExprId> {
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
        return class(world, scope.unit, (decl, args), span);
    }
    let what = world.special(scope.unit, name).unwrap_or_else(|| name.clone());
    if let "Iterator" | "Generator" | "AsyncIterator" | "AsyncGenerator" | "Awaitable" | "Coroutine" = &*what
    {
        return stepped(world, scope, (&what, id), span);
    }
    if !scope.in_program()
        && let Some(made) = library_form(world, scope, &what, inside)
    {
        return made;
    }
    match &*what {
        "Optional" => Ok(Type::union([annotated(world, scope, inside)?, Type::None])),
        "Union" => Ok(Type::union(all(world, scope, inside)?)),
        "Final" | "ClassVar" => annotated(world, scope, inside),
        "Annotated" => annotated(world, scope, *inner(world, scope.unit, inside).first().ok_or(Failed)?),
        "Callable" => callable(world, scope, inside),
        "Literal" => literal_form(world, scope, inside),
        "IO" => file_form(world, scope, id, inside),
        _ => unknown_form(world, scope, id),
    }
}

fn library_form(world: &mut World, scope: &Scope, what: &str, inside: ExprId) -> Option<Checked<Type>> {
    let made = match what {
        "type" => |_: &mut World, _: Type| Type::None,
        "Unlent" => |world: &mut World, of: Type| world.unlent(&of),
        "Lent" => |world: &mut World, of: Type| world.lented(&of),
        "Beyond" => |world: &mut World, of: Type| world.beyond_json(&of),
        "To" => |world: &mut World, of: Type| world.pointed(&of),
        "Raw" => |_: &mut World, of: Type| Type::Raw(of.into()),
        _ => return None,
    };
    Some(annotated(world, scope, inside).map(|of| made(world, of)))
}

fn file_form(world: &mut World, scope: &Scope, id: ExprId, inside: ExprId) -> Checked<Type> {
    let span = world.units[scope.unit].module.exprs[id].span;
    let bytes = world.library_class(classes::BYTES).unwrap_or(usize::MAX);
    match annotated(world, scope, inside)? {
        Type::Str => special(world, scope, classes::TEXT_IO, span),
        of if of.class().is_some_and(|class| world.infos[large(class.0)].decl == bytes) => {
            special(world, scope, classes::BINARY_IO, span)
        }
        _ => unknown_form(world, scope, id),
    }
}

fn stepped(world: &mut World, scope: &Scope, (what, id): (&str, ExprId), span: Span) -> Checked<Type> {
    if let "Iterator" | "Generator" | "AsyncIterator" | "AsyncGenerator" = what {
        if !scope.in_program() {
            return iterator(world, scope, id).unwrap_or(Err(Failed));
        }
        if let ExprKind::Subscript(of, _) = world.units[scope.unit].module.exprs[id].kind
            && world.absent_name(of)
        {
            return Err(Failed);
        }
        let text = format!("`{what}[...]` is only the return type of a generator function");
        return world.pinned(span, &text);
    }
    let text = format!("`{what}[...]` is only the result of a `Callable[...]`");
    let help = Fix::help("pass the function, not the coroutine it makes: `Callable[[], Awaitable[...]]`");
    world.error_with(Code::InvalidTypeForm, span, text, help);
    Err(Failed)
}

fn tuple(world: &mut World, scope: &Scope, inside: ExprId) -> Checked<Type> {
    let written = inner(world, scope.unit, inside);
    if let [of, dots] = written.as_slice()
        && matches!(world.units[scope.unit].module.exprs[*dots].kind, ExprKind::Ellipsis)
    {
        let of = annotated(world, scope, *of)?;
        let many = world.library_class(classes::TUPLE).ok_or(Failed)?;
        return Ok(world.class_type(many, vec![of]));
    }
    Ok(Type::Tuple(all(world, scope, inside)?.into()))
}

fn callable(world: &mut World, scope: &Scope, inside: ExprId) -> Checked<Type> {
    let func = function_form(world, scope, inside)?;
    world.callable(func)
}

fn answered(world: &mut World, scope: &Scope, result: ExprId) -> Checked<Type> {
    let exprs = &world.units[scope.unit].module.exprs;
    if let ExprKind::Subscript(of, inside) = &exprs[result].kind
        && let ExprKind::Name(name) = &exprs[*of].kind
        && matches!(world.special(scope.unit, name).as_deref(), Some("Awaitable" | "Coroutine"))
        && let Some(gives) = inner(world, scope.unit, *inside).last()
    {
        let gives = annotated(world, scope, *gives)?;
        return world.iterator(Type::None, gives);
    }
    annotated(world, scope, result)
}

pub fn function_form(world: &mut World, scope: &Scope, inside: ExprId) -> Checked<FuncType> {
    let [params, result] = inner(world, scope.unit, inside)[..] else {
        unknown_form(world, scope, inside)?;
        return Err(Failed);
    };
    let mut given = Vec::new();
    for id in inner(world, scope.unit, params) {
        given.push(contract(world, scope, id)?);
    }
    let result = answered(world, scope, result)?;
    Ok(FuncType { params: given, result })
}
