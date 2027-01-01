use types::Type;
use types::syntax::diagnostics::{Edit, Fix, large};
use types::syntax::{ExprId, ExprKind, Exprs, Literal, Passing, Stmt, StmtKind, Unary};

use crate::flow::{each_expr, each_stmt};
use crate::goes::{falls_off, has_yield};
use crate::joined_types::packed;
use crate::signatures::literal_type;
use crate::world::World;

pub(crate) fn for_param(world: &World, at: usize, index: usize) -> Fix {
    let Some(param) = world.funcs[at].decl.and_then(|decl| decl.params.get(index)) else {
        return Fix::help("write its type after the name");
    };
    let none = if world.funcs[at].passed[index].contains(&Type::None) { " | None" } else { "" };
    let Some(shown) = passed(world, at, index) else {
        let used = first_use(world, at, &param.name)
            .map_or(String::new(), |u| format!("; the body uses it in `{u}`"));
        return Fix::help(format!("write its type after the name, as `{}: TYPE{none}`{used}", param.name));
    };
    if let Some(help) = unsettled(world, at, index, &param.name) {
        return Fix::help(help);
    }
    let text = format!(": {shown}");
    let mut edits = vec![Edit { span: param.span.at_end(), text: text.clone() }];
    let exprs = &world.units[world.funcs[at].scope.unit].module.exprs;
    if let Some(start) = param.default.map(|id| exprs[id].span.at_start()) {
        edits[0].span.end = start.start;
        edits[0].text.push_str(" = ");
    }
    Fix::safe(format!("write the type its calls pass: `{text}`"), edits)
}

fn unsettled(world: &World, at: usize, index: usize, name: &str) -> Option<String> {
    let kinds = &world.funcs[at].passed[index];
    let is_empty = |kind: &&Type| {
        let args = kind.class().map(|class| &world.infos[large(class.0)].args);
        args.is_some_and(|args| args.iter().any(Type::is_unknown)) || world.holds_nothing(kind)
    };
    if let Some(kind) = kinds.iter().find(is_empty) {
        let shown = kind.to_string();
        let kind = shown.split('[').next().unwrap_or(&shown);
        return Some(format!(
            "its calls pass an empty {kind}: write what it holds, as `{name}: {kind}[...]`"
        ));
    }
    let members: Vec<&Type> = kinds.iter().flat_map(Type::members).collect();
    let one = members.iter().find(|one| !matches!(one, Type::None | Type::Int | Type::Float | Type::Bool))?;
    let other = members.iter().find(|other| *other != one && ***other != Type::None)?;
    let func = &world.funcs[at];
    let exprs = &world.units[func.scope.unit].module.exprs;
    let is_it = |id: ExprId| exprs[id].name().is_some_and(|of| **of == *name);
    let mut found = None;
    each_expr(exprs, func.body, &mut |id| {
        if let ExprKind::Binary(_, left, right) = exprs[id].kind
            && (is_it(left) || is_it(right))
        {
            found = found.or(Some(id));
        }
    });
    let used = world.text(func.scope.unit, found?);
    Some(format!("its calls pass {other} and {one}, and `{used}` needs one type: write a function for each"))
}

pub(crate) fn passed(world: &World, at: usize, index: usize) -> Option<String> {
    let func = &world.funcs[at];
    let mut kinds = func.passed[index].clone();
    let default = func.decl.and_then(|decl| decl.params.get(index)?.default);
    let Some(parts) = default.and_then(|id| world.default_kinds(func.scope.unit, id)) else {
        return world.joined_text(&kinds, false);
    };
    if parts.contains(&Type::Unknown) || kinds.iter().any(|kind| !matches!(kind, Type::Tuple(_))) {
        return None;
    }
    kinds.push(Type::Tuple(parts.into()));
    let items = kinds.iter().flat_map(|kind| match kind {
        Type::Tuple(all) => all.to_vec(),
        _ => Vec::new(),
    });
    let item = world.joined_text(&items.collect::<Vec<_>>(), false)?;
    Some(packed(Passing::Rest, item))
}

fn first_use(world: &World, at: usize, name: &str) -> Option<String> {
    let func = &world.funcs[at];
    let exprs = &world.units[func.scope.unit].module.exprs;
    let mut found: Option<ExprId> = None;
    each_expr(exprs, func.body, &mut |id| {
        if found.is_none() && uses(exprs, id, name) {
            found = Some(id);
        }
    });
    found.map(|id| world.text(func.scope.unit, id).to_owned())
}

fn uses(exprs: &Exprs, id: ExprId, name: &str) -> bool {
    let is_it = |id: &ExprId| matches!(&exprs[*id].kind, ExprKind::Name(n) if &**n == name);
    match &exprs[id].kind {
        ExprKind::Binary(_, a, b) | ExprKind::Subscript(a, b) => is_it(a) || is_it(b),
        ExprKind::Unary(_, a) | ExprKind::Attribute(a, _) => is_it(a),
        ExprKind::Compare(a, rest) => is_it(a) || rest.iter().any(|(_, b)| is_it(b)),
        ExprKind::Call(call) => call.args.iter().any(is_it) || call.keywords.iter().any(|k| is_it(&k.value)),
        _ => false,
    }
}

pub(crate) fn shown_result(world: &World, at: usize) -> Option<Type> {
    let func = &world.funcs[at];
    literal_result(&world.units[func.scope.unit].module.exprs, func.body, true)
}

fn plain_type(exprs: &Exprs, id: ExprId) -> Option<Type> {
    match &exprs[id].kind {
        ExprKind::Literal(Literal::HugeInt) => None,
        ExprKind::Literal(value) => Some(literal_type(value)),
        ExprKind::Text(_) => Some(Type::Str),
        ExprKind::Unary(how, of) if *how != Unary::Not => plain_type(exprs, *of),
        ExprKind::Tuple(all) if !all.is_empty() => {
            let parts: Option<Vec<Type>> = all.iter().map(|id| plain_type(exprs, *id)).collect();
            parts.filter(|parts| !parts.contains(&Type::None)).map(|parts| Type::Tuple(parts.into()))
        }
        _ => None,
    }
}

pub(crate) fn literal_result(exprs: &Exprs, body: &[Stmt], whole: bool) -> Option<Type> {
    let mut kinds: Vec<Option<Type>> = Vec::new();
    each_stmt(body, &mut |stmt| {
        if let StmtKind::Return(value) = &stmt.kind {
            kinds.push(value.map_or(Some(Type::None), |id| plain_type(exprs, id)));
        }
    });
    let (gives, falls) = (kinds.iter().any(|kind| *kind != Some(Type::None)), falls_off(exprs, body));
    let is_mixed = gives && (falls || kinds.iter().any(|kind| matches!(kind, None | Some(Type::None))));
    if whole && (is_mixed || has_yield(exprs, body) || (kinds.is_empty() && !falls)) {
        return None;
    }
    let mut known = kinds.into_iter().flatten();
    let Some(first) = known.next() else {
        return whole.then_some(Type::None);
    };
    known.all(|k| k == first).then_some(first)
}
