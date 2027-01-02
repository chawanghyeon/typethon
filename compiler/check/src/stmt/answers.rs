use std::sync::Arc;
use types::Type;
use types::syntax as ast;
use types::syntax::diagnostics::{Code, Diagnostic};

use crate::context::FnCx;
use declare::class::protocols::is_stub;
use declare::func::signatures::is_lender;

impl FnCx<'_, '_> {
    pub(crate) fn note_broken(&mut self, before: usize) {
        let is_broken = self.world.errors[before..].iter().any(|error| error.code != Code::ReadonlyParameter);
        self.world.func_mut(self.id).is_broken = is_broken;
    }

    fn infers_result(&self) -> bool {
        let is_open = |decl: &ast::Function| decl.result.is_none() && !decl.name.starts_with('<');
        self.scope.in_program() && self.made.is_none() && self.world.func(self.id).decl.is_some_and(is_open)
    }

    pub(super) fn answers_also(&mut self, got: &Type) -> bool {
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

    pub(super) fn ends_also(&mut self, known: &Type, got: &Type) -> bool {
        let is_open = self.world.func(self.id).result.is_none() && self.infers_result();
        let is_apart = !known.is_unknown() && known != got && (*known == Type::None || *got == Type::None);
        let span = self.world.func(self.id).span;
        is_open && is_apart && self.learn(span, Type::union([known.clone(), got.clone()]))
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

    fn stub_result(&mut self) -> Option<Type> {
        let func = self.world.func(self.id);
        let is_open = func.result.is_none() && self.yields.is_none();
        let (name, home) = (func.name.clone(), func.home?);
        if !is_open || !self.scope.in_program() || !is_stub(self.exprs, func.body) {
            return None;
        }
        let mut found = Vec::new();
        for decl in self.world.overriding(home, &name) {
            if !self.world.class_vars(decl).is_empty() {
                continue;
            }
            let class = self.world.class_type(decl, Vec::new()).class()?;
            let method = self.world.method(class, &name).filter(|method| *method != self.id);
            if let Some(method) = method {
                let given = &self.world.at_least_checked(method).result;
                found.push(given.clone().unwrap_or(Type::Unknown));
            }
        }
        let first = found.first()?.clone();
        Some(if found.iter().all(|kind| *kind == first) { first } else { Type::Unknown })
    }

    fn iterator_given(&mut self, gives: Option<Type>, result: Type, has_failed: bool) -> Type {
        let gives = gives.filter(|gives| !has_failed || !gives.is_unknown());
        if has_failed && gives.is_none() {
            return Type::Unknown;
        }
        let gives = self.told_gives(gives.unwrap_or(Type::None));
        self.world.iterator(gives, result).unwrap_or(Type::Unknown)
    }

    fn settles_yields(&mut self, ends: bool, has_failed: bool) {
        let is_open = self.world.func(self.id).result.is_none();
        if let Some(yields) = self.yields.as_mut().filter(|yields| is_open && yields.result.is_unknown()) {
            yields.result = Type::None;
        }
        let is_left = is_open && ends && self.world.func(self.id).is_written();
        if let Some(yields) = self.yields.as_mut().filter(|yields| is_left && !yields.delegates) {
            yields.result = Type::union([yields.result.clone(), Type::None]);
        }
        if let Some(yields) = &self.yields {
            let (gives, result) = (yields.gives.clone(), yields.result.clone());
            let made = self.iterator_given(gives, result, has_failed);
            self.world.func_mut(self.id).result.get_or_insert(made);
        }
    }

    pub(crate) fn settled(&mut self, before: usize) -> Type {
        let has_failed = self.world.errors.len() != before;
        let ends = self.reached && !has_failed;
        if self.made.is_some() {
            return self.world.func(self.id).result.clone().unwrap_or(Type::Unknown);
        }
        self.settles_yields(ends, has_failed);
        let answers = self.yields.as_ref().map(|yields| yields.result.clone());
        let is_done = self.yields.as_ref().is_some_and(|yields| yields.delegates);
        let stubbed = self.stub_result();
        let ends = ends && stubbed.is_none();
        let func = self.world.func_mut(self.id);
        func.result = func.result.take().or(stubbed);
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
