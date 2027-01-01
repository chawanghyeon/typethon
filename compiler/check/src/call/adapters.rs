use types::syntax::Name;
use types::syntax::diagnostics::{Code, Span};
use types::{ExprId, ExprKind, Hold, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::functions::Adapt;
use declare::name::names::functions;

impl FnCx<'_, '_> {
    pub(crate) fn adapted(&mut self, adapt: &Adapt) -> Vec<Stmt> {
        let span = self.world.func(self.id).span;
        self.reached = false;
        let made =
            if adapt.is_outside { self.outside_body(adapt, span) } else { self.adapted_body(adapt, span) };
        made.unwrap_or_default().into_iter().map(|kind| Stmt { kind, span }).collect()
    }

    pub(super) fn part_held(
        &mut self,
        own: ExprId,
        at: usize,
        points: bool,
        span: Span,
    ) -> Checked<(ExprId, Type)> {
        let class = self.of(own).class().ok_or(Failed)?;
        let kind = self.world.classes[class].fields[at].kind.clone();
        let field = self.add(ExprKind::Field(own, at), kind.clone(), span);
        let Type::Raw(of) = &kind else { return Ok((field, kind)) };
        if !points {
            return Ok((field, kind));
        }
        let of = (**of).clone();
        let zero = self.literal_int(0, span);
        let reads = self.world.library_for(functions::RAW_AT, vec![of.clone()])?;
        Ok((self.called((reads, false), vec![field, zero], of.clone(), span), of))
    }

    fn adapted_body(&mut self, adapt: &Adapt, span: Span) -> Checked<Vec<StmtKind>> {
        let (mut args, mut before) = (Vec::new(), Vec::new());
        let own = *self.names.get("self").ok_or(Failed)?;
        let own = self.local_read(own, span);
        let waits = self.world.func(self.id).waits;
        for (at, points) in adapt.pointed.iter().enumerate() {
            let (part, of) = self.part_held(own, at + 1, *points, span)?;
            if !waits {
                args.push(part);
                continue;
            }
            let is_copied = !points && self.world.classes.is_shared(&of);
            let held = self.held(&Name::from(""), of, span, if is_copied { Hold::Own } else { Hold::Ref });
            before.push(self.starts(held, part));
            args.push(self.local_read(held, span));
        }
        let params = self.world.func(self.id).params.clone().unwrap_or_default();
        for param in params.iter().skip(1) {
            let local = *self.names.get(&param.name).ok_or(Failed)?;
            args.push(self.local_read(local, span));
        }
        let made = self.aimed(&adapt.target, args, span)?;
        let wanted = self.world.func(self.id).result.clone().unwrap_or(Type::None);
        let answer = self.yields.as_ref().map(|yields| yields.result.clone());
        let wanted = answer.unwrap_or(wanted);
        let made = if waits { self.awaited_made(made, span)? } else { made };
        if wanted == Type::None {
            before.extend([StmtKind::Expr(made), StmtKind::Return(None)]);
            return Ok(before);
        }
        let got = self.of(made);
        match self.fitted(made, &wanted) {
            Some(made) => {
                before.push(StmtKind::Return(Some(made)));
                Ok(before)
            }
            None => {
                let text = format!("this function gives {got}, but its place takes one that gives {wanted}");
                self.fail(Code::InvalidArgumentType, span, text)
            }
        }
    }
}
