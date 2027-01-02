use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Many};
use types::{ExprId, FuncId, StmtKind};

use crate::Checked;
use crate::context::FnCx;
use crate::stmt::sources::wrapped;
use declare::read::flow::walk;

const TAKES: [(&str, &str); 2] = [("extend", "append"), ("update", "add")];

impl FnCx<'_, '_> {
    pub(crate) fn added_each(
        &mut self,
        made: ExprId,
        (name, call): (&str, &ast::Call),
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Some((_, adds)) = TAKES.iter().find(|(takes, _)| *takes == name) else {
            return Ok(None);
        };
        let ([items], true) = (call.args.as_slice(), call.keywords.is_empty() && self.scope.in_program())
        else {
            return Ok(None);
        };
        if name == "extend" && self.is_bytearray(&self.of(made)) {
            return self.bytes_added(made, *items, span);
        }
        let Some(class) = self.of(made).class().filter(|_| self.is_stepped(call.callee, *items)) else {
            return Ok(None);
        };
        let info = &self.world.infos[large(class.0)];
        let (decl, args) = (info.decl, info.args.clone());
        let add = self.world.method(class, adds).filter(|_| args.len() == 1);
        let takes_item = |id: &FuncId| self.world.func(*id).params.as_ref().is_some_and(|all| all.len() == 2);
        let Some(add) = add.filter(takes_item) else {
            return Ok(None);
        };
        if self.world.class_decls[decl].in_program() {
            return Ok(None);
        }
        self.changeable(made)?;
        let (local, out) = self.lent(made);
        let step = self.steps_over(*items, span)?;
        let given = self.fitted_items((name, &step.made), &args, true)?;
        let added = StmtKind::Expr(self.send(add, out, given, span)?);
        let mut body = vec![StmtKind::Set(local, made)];
        body.extend(wrapped(step.around, vec![added], span));
        let none = self.literal(&Literal::None, span)?;
        Ok(Some(self.blocked(body, none, span)))
    }

    fn is_stepped(&self, callee: ast::ExprId, items: ast::ExprId) -> bool {
        let exprs = self.exprs;
        let (Ast::Attribute(own, _), Ast::Many { how: Many::Each, over, .. }) =
            (&exprs[callee].kind, &exprs[items].kind)
        else {
            return false;
        };
        let root = |mut id: ast::ExprId| {
            while let Ast::Attribute(of, _) | Ast::Subscript(of, _) = &exprs[id].kind {
                id = *of;
            }
            exprs[id].name()
        };
        let Some((own, first)) = root(*own).zip(over.first()) else {
            return false;
        };
        let mut is_copied = false;
        walk(exprs, first.items, &mut |id| is_copied |= exprs[id].name() == Some(own));
        !is_copied && over.iter().all(|one| !one.is_async)
    }
}
