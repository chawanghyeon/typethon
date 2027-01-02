use types::syntax::diagnostics::Span;
use types::syntax::{Literal, Name};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::class::keyed::Keyed;
use declare::func::funcs::Derive;
use declare::name::names::functions;

impl FnCx<'_, '_> {
    pub(super) fn keys_read(&mut self, made: ExprId, faults: ExprId, wanted: &Type) -> Option<ExprId> {
        self.world.keyed(wanted)?;
        let any = self.world.any_type().ok()?;
        let func = self.world.derived_as(Derive::Checked, wanted, (Some(any), wanted.clone()));
        let span = self.tree[made].span;
        Some(self.add(ExprKind::Call(func, vec![made, faults]), wanted.clone(), span))
    }

    pub(super) fn checked_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let keyed = self.world.keyed(of).ok_or(Failed)?;
        let (made, faults) = (self.given(0, span), self.given(1, span));
        let names: String = keyed.fields[1..].iter().map(|field| format!("{};", field.name)).collect();
        let names = self.text_literal(&names, span);
        let order = self.library(functions::KEYS_READ, vec![made, names, faults], span)?;
        let (local, order_read) = self.kept(order);
        let mut parts = vec![order_read];
        for at in 1..keyed.fields.len() {
            parts.push(self.key_part((made, faults, order_read), &keyed, at, span).ok_or(Failed)?);
        }
        let whole = self.add(ExprKind::Make(parts), of.clone(), span);
        Ok(vec![StmtKind::Set(local, order), StmtKind::Return(Some(whole))])
    }

    fn key_part(
        &mut self,
        (made, faults, order): (ExprId, ExprId, ExprId),
        keyed: &Keyed,
        at: usize,
        span: Span,
    ) -> Option<ExprId> {
        let (name, known): (Name, Type) = (keyed.fields[at].name.clone(), keyed.known(at));
        let key = self.text_literal(&name, span);
        let (before, count, before_read) = self.faults_counted(faults, span)?;
        let item = self.library(functions::KEY_READ, vec![made, key], span).ok()?;
        let (local, item_read) = self.kept(item);
        let value = self.part_read(faults, &name, |cx| cx.read_any(item_read, faults, &known))?;
        if keyed.may_lack[at] {
            let has = self.library(functions::KEY_THERE, vec![order, key], span).ok()?;
            let none = self.literal(&Literal::None, span).ok()?;
            let none = self.fitted(none, &keyed.fields[at].kind)?;
            let value = self.fitted(value, &keyed.fields[at].kind)?;
            let value = self.blocked(vec![StmtKind::Set(local, item)], value, span);
            return Some(self.add(ExprKind::Choice(has, value, none), keyed.fields[at].kind.clone(), span));
        }
        let (part, part_read) = self.kept(value);
        let check = self.library(functions::KEY_CHECKED, vec![order, key, faults, before_read], span).ok()?;
        let all = vec![
            StmtKind::Set(before, count),
            StmtKind::Set(local, item),
            StmtKind::Set(part, value),
            StmtKind::Expr(check),
        ];
        Some(self.blocked(all, part_read, span))
    }

    pub(super) fn reads_keys(&self, of: &Type, seen: &mut Vec<Type>) -> bool {
        let Some(keyed) = self.world.keyed(of) else { return false };
        if seen.contains(of) {
            return true;
        }
        seen.push(of.clone());
        keyed.fields[1..].iter().all(|field| self.is_readable(&field.kind, seen))
    }
}
