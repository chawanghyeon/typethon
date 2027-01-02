use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprId as AstId, Name, Passing};
use types::{ExprId, Type};

use crate::Checked;
use crate::call::infer::plain_name;
use crate::context::FnCx;
use declare::class::unset::mentions;
use declare::func::infer::Binding;
use declare::world::in_program;

impl FnCx<'_, '_> {
    pub(super) fn bind_unsaid(&self, decl: &ast::Function, binding: &mut Binding, values: &[(Name, Type)]) {
        if !in_program(binding.unit) && &*decl.name != "__init__" {
            self.bind_gathered(decl, binding, values);
            self.bind_left_out(decl, binding, values);
        }
    }

    pub(super) fn within_bounds(
        &mut self,
        (unit, decl): (usize, &ast::Function),
        told: &[(Name, Type)],
        (given, span): (&[(usize, Option<ExprId>)], Span),
    ) -> Checked<()> {
        let Some(outside) = self.world.outside_bounds(unit, &decl.vars, told)? else {
            return Ok(());
        };
        let exprs = &self.world.units[unit].module.exprs;
        let names = |at: usize| {
            decl.params[at].annotation.is_some_and(|id| mentions(exprs, id, |one| *one == outside.var))
        };
        let wrong = given.iter().find(|(at, _)| names(*at)).and_then(|(_, made)| *made);
        let span = wrong.map_or(span, |made| self.tree[made].span);
        let text = format!(
            "`{}` of `{}` {}",
            outside.var,
            plain_name(&decl.name, self.world.is_builtin(unit, &decl.name)),
            outside.text
        );
        self.fail(Code::InvalidArgumentType, span, text)
    }

    fn bind_gathered(&self, decl: &ast::Function, binding: &mut Binding, values: &[(Name, Type)]) {
        let exprs = &self.world.units[binding.unit].module.exprs;
        let gathers = |param: &&ast::Param| matches!(param.passing, Passing::Rest | Passing::Named);
        for param in decl.params.iter().filter(gathers) {
            let var = param.annotation.and_then(|id| exprs[id].name());
            let Some(at) = binding.vars.iter().position(|one| Some(one) == var) else { continue };
            let mut given = values.iter().filter(|(name, _)| *name == param.name).map(|(_, of)| of);
            if given.clone().all(|of| self.world.classes.is_shared(of)) && given.next().is_some() {
                let given = values.iter().filter(|(name, _)| *name == param.name).map(|(_, of)| of.clone());
                binding.found[at] = Some(Type::union(binding.found[at].clone().into_iter().chain(given)));
            }
        }
    }

    fn bind_left_out(&self, decl: &ast::Function, binding: &mut Binding, values: &[(Name, Type)]) {
        let exprs = &self.world.units[binding.unit].module.exprs;
        let is_given =
            |param: &ast::Param| values.iter().any(|(name, of)| *name == param.name && *of != Type::None);
        let given = decl.params.iter().filter(|param| is_given(param)).filter_map(|param| param.annotation);
        let read: Vec<AstId> = given.chain(decl.result).collect();
        for (name, found) in binding.vars.iter().zip(&mut binding.found) {
            if found.is_none() && !read.iter().any(|id| mentions(exprs, *id, |one| one == name)) {
                *found = Some(Type::None);
            }
        }
    }
}
