use types::syntax::Literal;
use types::syntax::diagnostics::Span;
use types::{ExprId, Handler, Mode, ParamType, Stmt, StmtKind, Type};

use crate::call::python::Called;
use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::functions;

impl FnCx<'_, '_> {
    pub(super) fn frames_kept(&mut self) -> Checked<Type> {
        for helper in [
            functions::FRAME_BEGIN,
            functions::FRAME_STEP,
            functions::FRAME_ANSWER,
            functions::FRAME_END,
            functions::FRAME_LEFT,
        ] {
            let known = self.world.library(helper)?;
            self.world.at_least_checked(known);
        }
        let object = self.package_type()?;
        self.world.iterator(object.clone(), object)
    }

    pub(super) fn gives_items(&self, params: &[ParamType], called: &Called) -> bool {
        let is_kept = params
            .iter()
            .all(|param| param.mode != Mode::Change || self.changing_container(&param.kind).is_none());
        let parts = self.world.iterated(&called.result).filter(|_| is_kept);
        parts.is_some_and(|(gives, result)| {
            (called.waits && gives == Type::None || self.goes_out(&gives))
                && (result == Type::Never || self.goes_out(&result))
        })
    }

    pub(super) fn frame_body(&mut self, made: ExprId, span: Span) -> Checked<Vec<StmtKind>> {
        let (mut gives, result) = self.world.iterated(&self.of(made)).ok_or(Failed)?;
        let mut made = made;
        if gives == Type::None {
            made = self
                .made_by(functions::OUTSIDE_WAITS, vec![result.clone()], vec![made], span)
                .ok_or(Failed)?;
            gives = self.package_type()?;
        }
        let is_lent = gives.lent().is_some();
        let (local, read) = self.kept(made);
        let (first, item) = self.step_and_item(read, span)?;
        let (more, goes_on) = self.kept(first);
        let shown = self.answer_shown(item, (item, is_lent)).ok_or(Failed)?;
        let (kept, given) = self.kept(shown);
        let (caught, error) = self.caught_error(span)?;
        let throws = self.world.library_for(functions::THROWN_ON, vec![gives, result.clone()])?;
        let thrown = self.send(throws, read, vec![error], span)?;
        let again = self.step_again(read, span)?;
        let placed = |kind| vec![Stmt { kind, span }];
        let handler =
            Handler { classes: vec![self.error_class()?], caught, body: placed(StmtKind::Set(more, thrown)) };
        let gives = placed(StmtKind::Yield(Some(given), None));
        let gives = StmtKind::Try(gives, vec![handler], placed(StmtKind::Set(more, again)));
        let turn = [StmtKind::Set(kept, shown), gives].map(|kind| Stmt { kind, span }).to_vec();
        let answer = match result {
            Type::None | Type::Never => self.literal(&Literal::None, span)?,
            _ => self.own_answer(read, span)?,
        };
        let answer = self.answer_shown(answer, (answer, false)).ok_or(Failed)?;
        Ok(vec![
            StmtKind::Set(local, made),
            StmtKind::Yield(None, None),
            StmtKind::Set(more, first),
            StmtKind::While(goes_on, turn, Vec::new()),
            StmtKind::Return(Some(answer)),
        ])
    }
}
