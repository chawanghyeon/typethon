use resolve::ModuleValue;
use types::syntax::diagnostics::Code;
use types::{ExprKind, Stmt, StmtKind, Type};

use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(crate) fn module_values(&mut self) -> Vec<Stmt> {
        let mut out = Vec::new();
        let (own, library): (Vec<usize>, Vec<usize>) =
            (0..self.world.values.len()).partition(|at| self.world.values[*at].unit == 0);
        for at in library.into_iter().chain(own) {
            let value = &self.world.values[at];
            let unit = &self.world.units[value.unit];
            let written: &ModuleValue = &unit.found.values[value.at];
            let is_plain = written
                .start
                .as_ref()
                .is_some_and(|start| value.kind.as_ref() == Some(&crate::signatures::literal_type(start)));
            if is_plain {
                continue;
            }
            self.until = at;
            self.scope.unit = value.unit;
            self.exprs = &unit.module.exprs;
            let span = self.exprs[written.target].span;
            match self.module_value_made(at) {
                Ok(kind) => out.push(Stmt { kind, span }),
                Err(_) => {
                    self.world.values[at].kind.get_or_insert(Type::Unknown);
                }
            }
        }
        out
    }

    fn module_value_made(&mut self, at: usize) -> Checked<StmtKind> {
        let value = &self.world.values[at];
        let written = &self.world.units[value.unit].found.values[value.at];
        let (id, name, kind) = (written.written, written.name.clone(), value.kind.clone());
        let is_open = self.world.takes_items(value.unit, written.annotation);
        let made =
            if is_open { self.items_for(id, kind.as_ref()) } else { self.expected(id, kind.as_ref()) }?;
        let got = self.slot(made);
        let kind = kind.unwrap_or(got.clone());
        self.world.values[at].kind = Some(kind.clone());
        let span = self.exprs[id].span;
        let Some(made) = self.fitted(made, &kind) else {
            if let Some(failed) = self.not_a_part(&self.told_of(made), &kind, span) {
                return Err(failed);
            }
            let text = format!("cannot assign {got} to `{name}` of type {kind}");
            return self.fail(Code::InvalidAssignment, span, text);
        };
        let place = self.add(ExprKind::Global(at), kind, span);
        Ok(StmtKind::Store(place, made))
    }
}
