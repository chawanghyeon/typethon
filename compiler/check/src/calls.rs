use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, Type};

use crate::Checked;
use crate::builtins::{Builtin, builtin};
use crate::stmts::FnCx;

impl FnCx<'_, '_> {
    fn is_taken(&self, name: &str) -> bool {
        self.names.contains_key(name)
            || self.stored.contains(name)
            || self.world.named(self.unit, name).is_some()
            || self.module_value(name).is_some()
    }

    pub(crate) fn is_builtin(&self, callee: ast::ExprId, wanted: &str) -> bool {
        matches!(&self.exprs[callee].kind, Ast::Name(name) if &**name == wanted && !self.is_taken(name))
    }

    pub(crate) fn call(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let exprs = self.exprs;
        let place = exprs[call.callee].span;
        let Ast::Name(name) = &exprs[call.callee].kind else {
            return self.unsupported("this form of call", span);
        };
        let is_variable = self.names.contains_key(name) || self.stored.contains(name);
        if !is_variable && let Some(id) = self.world.named(self.unit, name) {
            return self.invoke(id, call, span);
        }
        if self.is_taken(name) {
            let made = self.expr(call.callee)?;
            let text = format!("`{name}` is {}, which cannot be called", self.tree[made].of);
            return self.fail(Code::InvalidCall, span, text);
        }
        let Some(known) = builtin(name) else {
            return self.fail(Code::UnresolvedReference, place, format!("`{name}` is not defined"));
        };
        if known != Builtin::Print && !call.keywords.is_empty() {
            return self.fail(Code::UnsupportedSyntax, span, "keyword arguments are not supported");
        }
        self.builtin(known, name, call, span)
    }

    pub(crate) fn numbers(&mut self, name: &str, args: &[ast::ExprId]) -> Checked<Vec<ExprId>> {
        let mut out = Vec::new();
        for (at, id) in args.iter().enumerate() {
            let made = self.expr(*id)?;
            let got = self.tree[made].of.clone();
            if got != Type::Int {
                let text = format!("argument {} of `{name}` must be int, got {got}", at + 1);
                return self.fail(Code::InvalidArgumentType, self.exprs[*id].span, text);
            }
            out.push(made);
        }
        Ok(out)
    }
}
