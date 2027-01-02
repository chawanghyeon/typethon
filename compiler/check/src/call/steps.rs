use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Many};
use types::{ExprId, ExprKind, FuncId, ParamType, Type};

use crate::call::args::Arguments;
use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::infer::Binding;
use declare::func::iterators::NEXT;
use declare::func::lent::inside;
use declare::func::nested::Nested;
use declare::name::names::{classes, functions};

impl FnCx<'_, '_> {
    pub(super) fn items_given(
        &mut self,
        (unit, annotation): (usize, Option<ast::ExprId>),
        given: ast::ExprId,
        wanted: Option<&Type>,
    ) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Some(later) = exprs.later(given).filter(|_| self.world.takes_steps(unit, annotation)) {
            let span = exprs[given].span;
            let nested = Nested { decl: &later.decl, span, owner: self.id };
            return self.made_by_expression(&nested, &later.call, span);
        }
        if let Ast::Many { how: Many::Each, .. } = exprs[given].kind {
            return self.unsupported("a generator expression here", exprs[given].span);
        }
        self.iterates = Some(given);
        if let Some((gives, result)) = self.held_steps(given)
            && self.world.takes_steps(unit, annotation)
        {
            let made = self.expr(given)?;
            if self.yields.is_none() && !self.scope.in_program() {
                return Ok(made);
            }
            let lends = self.world.library_for(functions::STEPS_LENT, vec![gives, result])?;
            return self.send(lends, made, Vec::new(), exprs[given].span);
        }
        self.items_for(given, wanted, self.world.takes_order(unit, annotation))
    }

    pub(super) fn object_steps(
        &mut self,
        made: ExprId,
        may_step: bool,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let itself = self.method_of(made, "__iter__").filter(|func| self.world.gives_itself(*func));
        let Some(next) = itself.and_then(|_| self.method_of(made, NEXT)).filter(|_| may_step) else {
            return Ok(None);
        };
        let args = vec![self.of(made), self.result_of(next, span)?];
        let steps = self.world.library_for(functions::STEPS_ASKED, args)?;
        self.send(steps, made, Vec::new(), span).map(Some)
    }

    fn held_steps(&self, given: ast::ExprId) -> Option<(Type, Type)> {
        let local = self.names.get(self.exprs[given].name()?)?;
        self.world.iterated(&self.locals[large(local.0)].kind)
    }

    pub(super) fn steps_taken(&self, (id, param): (FuncId, &ParamType), got: &Type) -> Option<Type> {
        let func = self.world.func(id);
        let written = func.decl?.params.iter().find(|one| one.name == param.name)?.annotation;
        let (gives, _) = self.world.iterated(got)?;
        let of = self.world.args_as(&param.kind, classes::LIST)?.first().cloned()?;
        (self.world.takes_steps(func.scope.unit, written) && self.world.fits(&gives, &of)).then_some(of)
    }

    fn runs_as_written(&self, all: &Arguments) -> bool {
        let class = all.own.and_then(|own| self.of(own).class());
        class.is_some_and(|class| {
            self.world.overriding(self.world.infos[large(class.0)].decl, &all.name).is_empty()
        })
    }

    pub(super) fn taken_by_steps(
        &mut self,
        all: &mut Arguments,
        (place, of): (usize, Type),
        value: ExprId,
    ) -> Checked<()> {
        let span = self.tree[value].span;
        if all.is_virtual && self.runs_as_written(all) {
            all.is_virtual = false;
            let own = all.own.map(|own| self.of(own)).ok_or(Failed)?;
            all.id = self.world.stepped(all.id, 0, own)?;
        }
        if all.is_virtual {
            let name = &all.name;
            let text =
                format!("`{name}` has a version in a subclass, so it takes a list here, not an iterator");
            let fix = Fix::help("make a list of the items first, as `list(...)`");
            return self.fail_with(Code::InvalidArgumentType, span, text, fix);
        }
        let all_given = self.world.iterated(&self.of(value));
        let value = match all_given.filter(|(gives, _)| *gives != of) {
            Some((gives, result)) => {
                let widens = self.world.library_for(functions::WIDENED, vec![gives, result, of])?;
                let result = self.result_of(widens, span)?;
                self.called((widens, false), vec![value], result, span)
            }
            None => value,
        };
        all.id = self.world.stepped(all.id, place, self.of(value))?;
        all.params = self.world.func(all.id).params.clone();
        all.made.push((place, value));
        Ok(())
    }

    pub(super) fn bind_items(
        &mut self,
        decl: &ast::Function,
        binding: &mut Binding,
        span: Span,
    ) -> Checked<()> {
        for (at, var) in decl.vars.iter().enumerate() {
            let exprs = &self.world.units[binding.unit].module.exprs;
            let (Some(bound), Some(Some(held))) = (var.bound, binding.found.get(at).cloned()) else {
                continue;
            };
            let Ast::Subscript(_, item) = exprs[bound].kind else { continue };
            let held = inside(&held).clone();
            if binding.bind_base(self.world, bound, &held) {
                continue;
            }
            let local = self.hidden(held.clone(), span);
            let read = self.add(ExprKind::Local(local), held, span);
            let gives = self.object_source(read, span)?.gives;
            let given = self.joined_up(gives, span);
            let of = self.world.lented(&self.of(given));
            binding.bind(self.world, item, &of);
        }
        Ok(())
    }
}
