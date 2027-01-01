use types::Type;
use types::syntax::{ExprId, ExprKind, Exprs, Literal, Passing, Stmt, StmtKind, Unary};

use crate::func::goes::{falls_off, has_yield};
use crate::func::signatures::literal_type;
use crate::kind::joined_types::packed;
use crate::read::flow::each_stmt;
use crate::world::World;

pub fn passed(world: &World, at: usize, index: usize) -> Option<String> {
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

pub fn shown_result(world: &World, at: usize) -> Option<Type> {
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

pub fn literal_result(exprs: &Exprs, body: &[Stmt], whole: bool) -> Option<Type> {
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
