use types::Type;
use types::syntax as ast;
use types::syntax::diagnostics::Code;

use crate::context::FnCx;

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
}
