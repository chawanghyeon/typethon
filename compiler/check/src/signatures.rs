use std::sync::Arc;

use resolve::{Folded, fold};
use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span, small};
use types::syntax::{self as ast, ExprKind, Literal, Name, Passing};
use types::{Constant, FuncId, Mode, ParamType, Start, Type};

use crate::flow::each_expr;
use crate::funcs::{Func, Scope};
use crate::withs::is_exit;
use crate::world::in_program;
use crate::world::{PROGRAM, World};
use crate::{Checked, Failed, evidence, kinds};

pub(crate) const DEFAULT: &str =
    "a default value is built from literals, operators, tuples and earlier module constants";

pub(crate) fn literal_type(value: &Literal) -> Type {
    match value {
        Literal::None => Type::None,
        Literal::Bool(_) => Type::Bool,
        Literal::Int(_) | Literal::HugeInt => Type::Int,
        Literal::Float(_) => Type::Float,
        Literal::Str(_) => Type::Str,
        Literal::Bytes(_) => Type::Unknown,
    }
}

fn told_literal(value: &Literal) -> Type {
    Constant::of(value).map_or_else(|| literal_type(value), |value| Type::values(vec![value]))
}

pub(crate) fn as_float(world: &World, unit: usize, id: ast::ExprId) -> Option<Fix> {
    let expr = &world.units[unit].module.exprs[id];
    let ExprKind::Literal(Literal::Int(n)) = &expr.kind else {
        return None;
    };
    let text = format!("{n}.0");
    Some(Fix::unsafe_one(format!("make it a float: `{text}`"), vec![Edit { span: expr.span, text }]))
}

pub(crate) fn told_mismatch(name: &str, wanted: &Type, got: &Type) -> String {
    if name.starts_with("$default") {
        return format!("this default must be {wanted}, got {got}");
    }
    format!("cannot assign {got} to `{name}` of type {wanted}")
}

fn mismatch(world: &mut World, unit: usize, id: ast::ExprId, what: (&Name, &Type, &Type)) {
    let (name, wanted, got) = what;
    let span = world.units[unit].module.exprs[id].span;
    let text = told_mismatch(name, wanted, got);
    let mut found = Diagnostic::new(Code::InvalidAssignment, span, text);
    found.fix = if *wanted == Type::Float { as_float(world, unit, id) } else { None };
    world.errors.push(found);
}

pub(crate) fn values(world: &mut World) {
    for at in 0..world.values.len() {
        let value = &world.values[at];
        let unit = value.unit;
        let written = &world.units[unit].found.values[value.at];
        let (name, annotation, start) = (written.name.clone(), written.annotation, written.start.clone());
        let (given, written_changes) = (written.written, written.changes);
        let got = start.as_ref().map(literal_type);
        let told = start.as_ref().map(told_literal);
        let Some(annotation) = annotation else {
            if got == Some(Type::None) && written_changes && in_program(unit) {
                world.open_value(at, vec![Type::None]);
            } else {
                world.values[at].kind = got;
            }
            continue;
        };
        let scope = Scope { unit, ..Scope::default() };
        let wanted = match name.starts_with('$') {
            true => kinds::contract(world, &scope, annotation).map(|(_, kind)| kind),
            false => kinds::annotated(world, &scope, annotation),
        };
        let wanted = wanted.unwrap_or(Type::Unknown);
        if let (Some(got), Some(told)) = (got, told)
            && !wanted.is_unknown()
            && !world.fits(&told, &wanted)
        {
            mismatch(world, unit, given, (&name, &wanted, &got));
        }
        world.values[at].kind = Some(wanted);
    }
}

pub(crate) const TOLD: &str = "$told";
pub(crate) const QUOTED: &str = "$quoted";

fn changes_own(func: &Func, exprs: &ast::Exprs, decl: &ast::Function) -> bool {
    &*decl.name == "__post_init__" || func.has(exprs, "setter")
}

fn answer(world: &mut World, scope: &Scope, decl: &ast::Function) -> (bool, Option<Type>) {
    let Some(written) = decl.result else {
        return (false, None);
    };
    if decl.gives_self {
        return (false, Some(Type::None));
    }
    let Ok((is_lent, of)) = kinds::result(world, scope, written) else {
        return (false, Some(Type::Unknown));
    };
    if !is_lent || gives_value(world, scope.unit, &of) {
        return (false, Some(of));
    }
    let pointed = world.pointed(&of);
    let is_held = decl.is_async || matches!(pointed.lent(), Some(Type::Union(_)));
    if scope.in_program() && is_held && matches!(pointed, Type::To(_)) {
        return (false, Some(pointed));
    }
    (true, Some(of))
}

pub(crate) fn collect(world: &mut World, id: FuncId) {
    let func = world.func(id);
    let scope = func.scope.clone();
    let Some(decl) = func.decl else {
        return;
    };
    let exprs = &world.units[scope.unit].module.exprs;
    let is_method = func.home.is_some() && !func.has(exprs, "staticmethod");
    let makes = func.makes();
    let own = scope.own.clone().filter(|_| is_method);
    let takes_own = !(makes || func.has(exprs, "classmethod"));
    let builds = changes_own(func, exprs, decl);
    let is_leaving = is_method && is_exit(&decl.name);
    let (lends, result) = answer(world, &scope, decl);
    world.func_mut(id).lends = lends;
    let mut params = Vec::new();
    for (index, param) in decl.params.iter().enumerate() {
        if let (0, Some(own)) = (index, &own) {
            params.extend(takes_own.then(|| receiver(world, &scope, (param, builds), own)));
            continue;
        }
        if is_leaving && index < 4 {
            params.extend(passed_error(world, param).map(Ok));
            continue;
        }
        let is_new = once(world, &decl.params[..index], param);
        params.push(is_new.and_then(|()| parameter(world, &scope, (id, index), param)));
    }
    params.extend(own.iter().filter(|_| makes).flat_map(|own| told_params(world, id, own)).map(Ok));
    let func = world.func_mut(id);
    func.params = params.into_iter().collect::<Checked<Vec<ParamType>>>().ok();
    func.result = result;
    if makes {
        func.result = own;
    }
    waits(world, id);
    finish(world, id);
}

fn waits(world: &mut World, id: FuncId) {
    let func = world.func(id);
    if func.makes() || !func.decl.is_some_and(|decl| decl.is_async) {
        return;
    }
    let is_open = func.result.is_none() && !world.has_yield(id);
    if is_open
        && evidence::literal_result(&world.units[func.scope.unit].module.exprs, func.body, true)
            != Some(Type::None)
    {
        return;
    }
    let result = func.result.clone().unwrap_or(Type::None);
    if world.waited_items(&result).is_none() || !world.has_yield(id) {
        world.func_mut(id).result = world.iterator(Type::None, result).ok();
    }
}

fn finish(world: &mut World, id: FuncId) {
    let func = world.func(id);
    let exprs = &world.units[func.scope.unit].module.exprs;
    let is_lender = is_lender(func, exprs);
    if is_lender
        && let Some((gives, result)) = world.func(id).result.clone().and_then(|of| world.iterated(&of))
    {
        world.func_mut(id).result = world.iterator(Type::Raw(Arc::new(gives)), result).ok();
    }
    if is_lender && let Some(gives) = world.func(id).result.clone().and_then(|of| world.waited_items(&of)) {
        world.func_mut(id).result = world.async_iterator(Type::Raw(Arc::new(gives))).ok();
    }
    if !is_lender
        && let Some((gives, result)) = world.func(id).result.clone().and_then(|of| world.iterated(&of))
        && gives != Type::None
    {
        let gives = world.yielded_parts(id, &gives);
        world.func_mut(id).result = world.iterator(gives, result).ok();
    }
    if world.gives_itself(id) {
        let is_async = world.func(id).decl.is_some_and(|decl| decl.is_async);
        let result = if is_async { world.iterator(Type::None, Type::None).ok() } else { Some(Type::None) };
        world.func_mut(id).result = result;
    }
}

fn told_params(world: &mut World, id: FuncId, own: &Type) -> Vec<ParamType> {
    let made = |name: &str, kind: Type, default: &str| ParamType {
        name: name.into(),
        kind,
        mode: Mode::Read,
        passing: Passing::Keyword,
        default: Some(Start::Literal(Literal::Str(default.into()))),
    };
    let is_told = own.class().is_some_and(|class| world.is_told(class));
    world.func_mut(id).is_told = is_told;
    let quoted = Type::union([Type::Str, Type::None]);
    if is_told { vec![made(TOLD, Type::Str, ""), made(QUOTED, quoted, "()")] } else { Vec::new() }
}

fn passed_error(world: &mut World, param: &ast::Param) -> Option<ParamType> {
    if matches!(param.passing, Passing::Rest | Passing::Named) {
        return None;
    }
    let base = world.error_type().ok()?;
    let kind = Type::union([base, Type::None]);
    let default = param.default.map(|_| Start::Literal(Literal::None));
    Some(ParamType { name: param.name.clone(), kind, mode: Mode::Read, passing: param.passing, default })
}

fn once(world: &mut World, earlier: &[ast::Param], param: &ast::Param) -> Checked<()> {
    if earlier.iter().all(|one| one.name != param.name) {
        return Ok(());
    }
    let text = format!("duplicate argument '{}' in function definition", param.name);
    world.error(Code::InvalidSyntax, param.span, text);
    Err(Failed)
}

fn receiver(
    world: &mut World,
    scope: &Scope,
    (param, is_builder): (&ast::Param, bool),
    own: &Type,
) -> Checked<ParamType> {
    let mode = param.annotation.map(|id| kinds::contract(world, scope, id)).transpose()?;
    let builds = param.annotation.is_none() && is_builder;
    let mode = mode.map_or(if builds { Mode::Change } else { Mode::Read }, |(mode, _)| mode);
    Ok(ParamType { name: param.name.clone(), kind: own.clone(), mode, passing: param.passing, default: None })
}

fn packs(world: &mut World, param: &ast::Param, kind: Type) -> Checked<ParamType> {
    let (name, mode, args) = match param.passing {
        Passing::Named => ("dict", Mode::Keep, vec![Type::Str, kind]),
        _ => ("tuple", Mode::Read, vec![kind]),
    };
    let decl = world.library_class(name).ok_or(Failed)?;
    let kind = world.class_type(decl, args);
    Ok(ParamType { name: param.name.clone(), kind, mode, passing: param.passing, default: None })
}

fn parameter(
    world: &mut World,
    scope: &Scope,
    at: (FuncId, usize),
    param: &ast::Param,
) -> Checked<ParamType> {
    let home = world.func(at.0).home;
    let is_equal = at.1 == 1 && matches!(&*world.func(at.0).name, "__eq__" | "__ne__");
    let exprs = &world.units[scope.unit].module.exprs;
    let is_any = param.annotation.is_some_and(|id| match &exprs[id].kind {
        ExprKind::Name(name) => &**name == "object",
        _ => false,
    });
    let kind = match (&scope.own, param.annotation) {
        (Some(own), Some(_)) if is_equal && is_any => {
            let class = own.class().ok_or(Failed)?;
            Some(Ok((Mode::Read, world.compares_with(class))))
        }
        (_, written) => written.map(|id| kinds::contract(world, scope, id)),
    };
    let default = param.default.map(|id| default_of(world, (scope.unit, home), id));
    let default = default.transpose()?;
    if let (None, Some(Start::Literal(value))) = (&kind, &default) {
        world.passed(at.0, at.1, literal_type(value));
    }
    let (mode, kind) = kind.unwrap_or(Err(Failed))?;
    if matches!(param.passing, Passing::Rest | Passing::Named) {
        return packs(world, param, kind);
    }
    if let (Some(id), Some(Start::Literal(value))) = (param.default, &default)
        && !world.fits(&told_literal(value), &kind)
    {
        mismatch(world, scope.unit, id, (&param.name, &kind, &literal_type(value)));
    }
    made_once(world, (scope.unit, at.0), param.default.filter(|_| is_made(&default)), (mode, &kind))?;
    Ok(ParamType { name: param.name.clone(), kind, mode, passing: param.passing, default })
}

fn is_made(default: &Option<Start>) -> bool {
    matches!(default, Some(Start::Value(_)))
}

fn made_once(
    world: &mut World,
    (unit, func): (usize, FuncId),
    id: Option<ast::ExprId>,
    (mode, kind): (Mode, &Type),
) -> Checked<()> {
    let does = match mode {
        Mode::Keep => "keeps",
        _ if world.func(func).lends => "lends",
        _ => return Ok(()),
    };
    let Some(id) = id.filter(|_| in_program(unit) && !world.classes.is_shared(kind)) else {
        return Ok(());
    };
    let text = format!(
        "CPython makes this value once and every call shares it, so a function that {does} it has no such default"
    );
    let fix = Fix::help(
        "take the value from each caller, or `None` as the default and make the value in the function",
    );
    world.error_with(Code::InvalidConstant, world.units[unit].module.exprs[id].span, text, fix);
    Err(Failed)
}

fn in_class(exprs: &ast::Exprs, body: &[ast::Stmt], (name, before): (&str, u32)) -> Option<Literal> {
    let given = body.iter().take_while(|stmt| stmt.span.start < before).filter_map(|stmt| {
        let (target, value) = match &stmt.kind {
            ast::StmtKind::Assign(targets, value) => (*targets.first()?, *value),
            ast::StmtKind::Annotated { target, value, .. } => (*target, (*value)?),
            _ => return None,
        };
        let is_it = matches!(&exprs[target].kind, ExprKind::Name(known) if **known == *name);
        is_it.then_some(value)
    });
    match &exprs[given.last()?].kind {
        ExprKind::Literal(value) => Some(value.clone()),
        _ => None,
    }
}

fn default_of(world: &mut World, (unit, home): (usize, Option<usize>), id: ast::ExprId) -> Checked<Start> {
    let of = &world.units[unit];
    let exprs = &of.module.exprs;
    let before = exprs[id].span.start;
    let body = home.map_or(&[][..], |home| &world.class_decls[home].decl.body);
    let earlier = |name: &str| {
        if let Some(value) = in_class(exprs, body, (name, before)) {
            return Some(value);
        }
        let value = &of.found.values[of.found.value(name)?];
        let stands_before = exprs[value.written].span.start < before;
        value.start.clone().filter(|_| stands_before && !value.changes)
    };
    let found = fold(&Folded { exprs, names: &earlier, allowed: DEFAULT }, id);
    let value = match &exprs[id].kind {
        ExprKind::Name(name) if found.is_err() => of.found.value(name),
        _ => None,
    };
    if let Some(at) = value.filter(|at| exprs[of.found.values[*at].written].span.start < before + 1) {
        return Ok(Start::Value(of.values + at));
    }
    found.map(Start::Literal).map_err(|error| {
        if world.errors.iter().all(|known| known.span != error.span) {
            world.errors.push(error);
        }
        Failed
    })
}

pub(crate) fn missing(world: &mut World) {
    for at in 0..world.funcs.len() {
        let id = FuncId(small(at));
        let func = world.func(id);
        let Some(decl) = func.decl.filter(|decl| func.scope.in_program() && !decl.name.starts_with('<'))
        else {
            continue;
        };
        let skipped = usize::from(func.home.is_some());
        let open = decl.params.iter().skip(skipped).any(|p| p.annotation.is_none());
        for (index, param) in decl.params.iter().enumerate().skip(skipped) {
            if param.annotation.is_none() {
                let fix = evidence::for_param(world, at, index);
                let text = format!("parameter `{}` needs a type annotation", param.name);
                let stars =
                    world.input.sources.text(param.span).chars().take_while(|one| *one == '*').count();
                let span = Span { start: param.span.start + small(stars), ..param.span };
                world.error_with(Code::MissingAnnotation, span, text, fix);
            }
        }
        let shown = if open { world.shown_result(id) } else { asked_result(world, at) };
        let own = world.func(id).scope.own.clone().filter(|_| crate::method_rules::is_update(&decl.name));
        let shown = own.or(shown);
        if let (None, Some(result)) = (decl.result, shown) {
            let span = world.func(id).span;
            let home = world.func(id).home.map(|home| format!("{}.", world.class_decls[home].decl.name));
            let name = format!("{}{}", home.unwrap_or_default(), world.func(id).name);
            let text = format!("function `{name}` needs a return annotation");
            let fix = match decl.is_async && world.has_yield(id) {
                true => async_fix(world, id, decl.signature_end),
                false => result_fix(world, decl.signature_end, &result),
            };
            world.error_with(Code::MissingAnnotation, span, text, fix);
        }
    }
}

fn asked_result(world: &World, at: usize) -> Option<Type> {
    let func = &world.funcs[at];
    if func.makes() {
        return Some(Type::None);
    }
    if func.is_broken || func.is_vague {
        return evidence::shown_result(world, at);
    }
    let result = func.result.clone()?;
    let answer = world.iterated(&result).filter(|_| func.is_async()).map(|(_, answer)| answer);
    Some(answer.unwrap_or(result)).filter(|of| *of != Type::Unknown)
}

pub(crate) fn result_fix(world: &World, after: Span, result: &Type) -> Fix {
    let written = match world.iterated(result) {
        Some((Type::Raw(gives), _)) if *gives == Type::None && !lends_at(world, after) => {
            return Fix::help("yield a value each time, and write its type: `-> Iterator[...]`");
        }
        Some((Type::Raw(gives), Type::None)) => format!("Iterator[{gives}]"),
        _ => result.to_string(),
    };
    written_fix(world, after, &written)
}

fn written_fix(world: &World, after: Span, written: &str) -> Fix {
    let edit = Edit { span: after, text: format!(" -> {written}") };
    let edits = [edit].into_iter().chain(world.type_imports(0, written)).collect();
    Fix::safe(format!("write the type it returns: `-> {written}`"), edits)
}

fn async_fix(world: &World, id: FuncId, after: Span) -> Fix {
    let (func, exprs) = (world.func(id), &world.units[PROGRAM].module.exprs);
    let mut is_bare = is_lender(func, exprs);
    each_expr(exprs, func.body, &mut |id| {
        is_bare &= !matches!(exprs[id].kind, ast::ExprKind::Yield(Some(_)))
    });
    match is_bare {
        true => written_fix(world, after, "AsyncIterator[None]"),
        false => Fix::help("write the type it yields: `-> AsyncIterator[...]`"),
    }
}

pub(crate) fn is_lender(func: &Func, exprs: &ast::Exprs) -> bool {
    ["contextmanager", "asynccontextmanager"].iter().any(|word| func.has(exprs, word))
}

fn lends_at(world: &World, signature_end: Span) -> bool {
    let exprs = &world.units[PROGRAM].module.exprs;
    let is_it = |func: &&Func| func.decl.is_some_and(|decl| decl.signature_end == signature_end);
    world.funcs.iter().find(is_it).is_some_and(|func| is_lender(func, exprs))
}

fn gives_value(world: &World, unit: usize, of: &Type) -> bool {
    in_program(unit) && world.classes.is_shared(of)
}
