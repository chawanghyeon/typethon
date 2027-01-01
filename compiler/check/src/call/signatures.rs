use types::syntax::diagnostics::{Code, Edit, Fix, Span, small};
use types::syntax::{self as ast};
use types::{FuncId, Type};

use crate::fix::evidence;
use declare::func::funcs::Func;
use declare::func::signatures::is_lender;
use declare::read::flow::each_expr;
use declare::world::{PROGRAM, World};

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
        let own =
            world.func(id).scope.own.clone().filter(|_| declare::class::method_rules::is_update(&decl.name));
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
        return declare::read::evidence::shown_result(world, at);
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

fn lends_at(world: &World, signature_end: Span) -> bool {
    let exprs = &world.units[PROGRAM].module.exprs;
    let is_it = |func: &&Func| func.decl.is_some_and(|decl| decl.signature_end == signature_end);
    world.funcs.iter().find(is_it).is_some_and(|func| is_lender(func, exprs))
}
