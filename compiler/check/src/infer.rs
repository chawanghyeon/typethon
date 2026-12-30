use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Binary, ExprId as AstId, ExprKind as Ast, Name};
use types::{ExprId, FuncType, Type};

use crate::context::FnCx;
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) struct Binding<'v> {
    pub(crate) unit: usize,
    pub(crate) vars: &'v [Name],
    pub(crate) found: Vec<Option<Type>>,
}

impl Binding<'_> {
    fn set(&mut self, world: &World, name: &Name, got: &Type) -> bool {
        let Some(at) = self.vars.iter().position(|var| var == name) else {
            return false;
        };
        let slot = &mut self.found[at];
        match slot {
            Some(known) if world.fits(got, known) => {}
            Some(known) if !world.fits(known, got) => {}
            _ => *slot = Some(got.clone()),
        }
        true
    }

    pub(crate) fn bind(&mut self, world: &World, pattern: AstId, got: &Type) {
        let exprs = &world.units[self.unit].module.exprs;
        match &exprs[pattern].kind {
            Ast::Name(name) => {
                self.set(world, name, got);
            }
            Ast::Binary(Binary::BitOr, left, right) => {
                let rest = got.without(|one| *one == Type::None);
                self.bind(world, *left, &rest);
                self.bind(world, *right, &rest);
            }
            Ast::Subscript(of, inside) => {
                let Ast::Name(name) = &exprs[*of].kind else {
                    return;
                };
                let special = world.special(self.unit, name);
                match special.as_deref() {
                    Some("inout" | "own" | "borrow" | "Optional") => self.bind(world, *inside, got),
                    _ => self.inside(world, name, *inside, got),
                }
            }
            _ => {}
        }
    }

    fn of_function(&mut self, world: &World, parts: &[AstId], func: &FuncType) {
        let exprs = &world.units[self.unit].module.exprs;
        if let [params, result] = parts
            && let Ast::List(params) = &exprs[*params].kind
        {
            for (param, (_, kind)) in params.iter().zip(&func.params) {
                self.bind(world, *param, kind);
            }
            self.bind(world, *result, &func.result);
        }
    }

    fn inside(&mut self, world: &World, name: &Name, inside: AstId, got: &Type) {
        let exprs = &world.units[self.unit].module.exprs;
        let parts = match &exprs[inside].kind {
            Ast::Tuple(all) => all.clone(),
            _ => vec![inside],
        };
        let given = match got {
            Type::Tuple(all) if &**name == "tuple" => all.to_vec(),
            Type::Raw(of) if &**name == "Raw" => vec![(**of).clone()],
            Type::Func(func) => return self.of_function(world, &parts, func),
            _ => match got.class().map(|id| &world.infos[large(id.0)]) {
                Some(info) if world.class_named(self.unit, name) == Some(info.decl) => info.args.clone(),
                _ => return,
            },
        };
        for (part, kind) in parts.into_iter().zip(given) {
            self.bind(world, part, &kind);
        }
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn inferred(
        &mut self,
        (unit, decl, skipped): (usize, &ast::Function, usize),
        vars: &[Name],
        call: &ast::Call,
        span: Span,
    ) -> Checked<(Vec<Type>, Vec<ExprId>)> {
        let wanted = self.wanted.take();
        let declared = Self::declared(decl, skipped);
        let written = self.placed(&decl.name, &declared, call, span)?;
        let mut binding = Binding { unit, found: vec![None; vars.len()], vars };
        if let (Some(result), Some(wanted)) = (decl.result, &wanted) {
            binding.bind(self.world, result, wanted);
        }
        let mut made = Vec::new();
        for (at, id) in written {
            let value = self.expr(id)?;
            if let Some(annotation) = decl.params[at + skipped].annotation {
                let got = self.of(value);
                binding.bind(self.world, annotation, &got);
            }
            made.push(value);
        }
        let mut args = Vec::new();
        for (name, found) in vars.iter().zip(binding.found) {
            let Some(found) = found else {
                let text = format!("nothing here tells what `{name}` of `{}` is", decl.name);
                let fix = Fix::help("give the variable that takes the result its type");
                return self.fail_with(Code::InvalidCall, span, text, fix);
            };
            args.push(found);
        }
        if args.iter().any(Type::is_unknown) { Err(Failed) } else { Ok((args, made)) }
    }
}
