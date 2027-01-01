use resolve::Bound;
use std::sync::Arc;
use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name};
use types::{Constant, Part, Type, Which};

use crate::func::funcs::Scope;
use crate::kind::kinds::{annotated, inner};
use crate::name::names::classes;
use crate::world::World;
use crate::{Checked, Failed};

pub(super) fn literal_form(world: &mut World, scope: &Scope, id: ast::ExprId) -> Checked<Type> {
    let mut members = Vec::new();
    for one in inner(world, scope.unit, id) {
        let exprs = &world.units[scope.unit].module.exprs;
        members.push(match &exprs[one].kind {
            Ast::Literal(Literal::None) => Type::None,
            _ => match constant(exprs, one) {
                Some(value) => Type::values(vec![value]),
                None => {
                    let text = "a `Literal[...]` holds texts, `int`s, bools and `None`";
                    world.error(Code::InvalidTypeForm, exprs[one].span, text);
                    return Err(Failed);
                }
            },
        });
    }
    world.has_parts = true;
    Ok(Type::union(members))
}

pub(super) fn new_type(world: &mut World, scope: &Scope, call: &ast::Call, span: Span) -> Checked<Type> {
    let exprs = &world.units[scope.unit].module.exprs;
    let [name, of] = call.args[..] else {
        world.error(Code::InvalidTypeForm, span, "`NewType` takes a name and a type");
        return Err(Failed);
    };
    let Ast::Literal(Literal::Str(name)) = &exprs[name].kind else {
        world.error(Code::InvalidTypeForm, span, "the name of a `NewType` is a text written here");
        return Err(Failed);
    };
    let of = annotated(world, scope, of)?;
    if !matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
        let text = format!("a `NewType` is over int, float, bool or str, not {of}");
        world.error(Code::InvalidTypeForm, span, text);
        return Err(Failed);
    }
    world.has_parts = true;
    Ok(Type::Part(Arc::new(Part { of, which: Which::Named(name.clone(), span) })))
}

pub fn constant(exprs: &ast::Exprs, id: ast::ExprId) -> Option<Constant> {
    match &exprs[id].kind {
        Ast::Literal(value) => Constant::of(value),
        Ast::Unary(ast::Unary::Neg, of) => match constant(exprs, *of)? {
            Constant::Int(value) => value.checked_neg().map(Constant::Int),
            Constant::Bool(_) | Constant::Str(_) => None,
        },
        _ => None,
    }
}

impl World<'_> {
    pub fn new_type_named(&self, unit: usize, name: &Name) -> Option<(usize, ast::ExprId)> {
        let (unit, Bound::Alias(id)) = self.bound(unit, name)? else {
            return None;
        };
        matches!(self.units[unit].module.exprs[id].kind, Ast::Call(_)).then_some((unit, id))
    }
}

impl World<'_> {
    pub fn shared_members(&self, of: &Type, by: &Type) -> Option<Type> {
        let is_number = |one: &Type| one.is_number() || *one == Type::Bool;
        let bytes = self.library_class(classes::BYTES);
        let is_bytes =
            |one: &Type| one.class().is_some_and(|class| Some(self.infos[large(class.0)].decl) == bytes);
        let is_plain = |one: &Type| is_number(one) || matches!(one, Type::Str | Type::None) || is_bytes(one);
        let is_alike = |one: &Type| {
            by.members().iter().any(|by| by == one || !is_plain(by) || is_number(by) && is_number(one))
        };
        let shared = of.without(|one| !is_alike(one));
        if shared == *of || shared == Type::Never || !of.members().iter().all(is_plain) {
            return None;
        }
        Some(shared)
    }
}
