use std::sync::Arc;

use types::Type;
use types::syntax as ast;
use types::syntax::diagnostics::{Code, Diagnostic};

use crate::context::FnCx;
use crate::signatures::is_lender;

impl FnCx<'_, '_> {
    pub(crate) fn note_broken(&mut self, before: usize) {
        let is_broken = self.world.errors[before..].iter().any(|error| error.code != Code::ReadonlyParameter);
        self.world.func_mut(self.id).is_broken = is_broken;
    }

    fn infers_result(&self) -> bool {
        let is_open = |decl: &ast::Function| decl.result.is_none() && !decl.name.starts_with('<');
        self.scope.unit == 0 && self.made.is_none() && self.world.func(self.id).decl.is_some_and(is_open)
    }

    pub(crate) fn answers_also(&mut self, got: &Type) -> bool {
        let Some(known) = self.world.func(self.id).result.clone().filter(|_| self.infers_result()) else {
            return false;
        };
        let is_empty = known.is_unknown() || self.world.is_open_type(&known);
        let wider = match (got, &known) {
            (got, known) if *got == *known => return false,
            (Type::None, _) | (_, Type::None) => Type::union([known.clone(), got.clone()]),
            _ if is_empty && !self.world.is_open_type(got) => got.clone(),
            _ => return false,
        };
        let is_new = wider != known;
        if is_new {
            self.answer = Some(wider);
            self.learned = true;
        }
        is_new
    }

    pub(crate) fn falls_off(&mut self) {
        if self.reached && self.yields.is_none() && !self.learned {
            self.answers_also(&Type::None);
        }
    }

    fn told_gives(&self, gives: Type) -> Type {
        let func = self.world.func(self.id);
        let is_wrapped =
            func.result.is_none() && !func.is_async() && (gives == Type::None || is_lender(func, self.exprs));
        if is_wrapped { Type::Raw(Arc::new(gives)) } else { gives }
    }

    pub(crate) fn settled(&mut self, before: usize) -> Type {
        let ends = self.reached && self.world.errors.len() == before;
        if self.made.is_some() {
            return self.world.func(self.id).result.clone().unwrap_or(Type::Unknown);
        }
        let is_open = self.world.func(self.id).result.is_none();
        if let Some(yields) = self.yields.as_mut().filter(|yields| is_open && yields.result.is_unknown()) {
            yields.result = Type::None;
        }
        if let Some(yields) = &self.yields {
            let gives = self.told_gives(yields.gives.clone().unwrap_or(Type::None));
            let made = self.world.iterator(gives, yields.result.clone()).unwrap_or(Type::Unknown);
            self.world.func_mut(self.id).result.get_or_insert(made);
        }
        let answers = self.yields.as_ref().map(|yields| yields.result.clone());
        let is_done = self.yields.as_ref().is_some_and(|yields| yields.delegates);
        let func = self.world.func_mut(self.id);
        let known = func.result.get_or_insert(Type::None).clone();
        let result = answers.unwrap_or(known);
        if ends && !is_done && !matches!(result, Type::None | Type::Unknown) {
            let text = format!("`{}` can reach its end without returning a value", func.name);
            let mut found = Diagnostic::new(Code::InvalidReturnType, func.span, text);
            found.fix = self.world.none_at_end(self.id, &result);
            self.world.errors.push(found);
        }
        result
    }
}
