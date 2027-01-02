use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, Type};

use crate::Checked;
use crate::context::FnCx;
use declare::name::names::{classes, methods};

impl FnCx<'_, '_> {
    pub(super) fn mapping_sent(
        &mut self,
        made: ExprId,
        name: &str,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        match (name, &call.args[..]) {
            ("update" | "subtract", [items]) if call.keywords.is_empty() => {
                self.poured((made, name), *items, span)
            }
            ("pop" | "get", [key, other]) if call.keywords.is_empty() => {
                let word = self.by_default(made, name, *other)?;
                let Some(word) = word else { return Ok(None) };
                let mut args = vec![*key];
                args.extend((word == "other").then_some(*other));
                let call = ast::Call { callee: call.callee, args, keywords: Vec::new() };
                self.sent_to(made, &format!("{name}__{word}").into(), &call, span).map(Some)
            }
            _ => Ok(None),
        }
    }

    fn by_default(&mut self, made: ExprId, name: &str, other: ast::ExprId) -> Checked<Option<&'static str>> {
        let Some(class) = self.of(made).class() else {
            return Ok(None);
        };
        let alone = if name == "get" { "1" } else { "none" };
        let known = [alone, "other"].map(|word| self.world.find_method(class, &format!("{name}__{word}")));
        let is_none = matches!(self.exprs[other].kind, Ast::Literal(ast::Literal::None));
        if is_none {
            return Ok(known[0].map(|_| alone));
        }
        if known[1].is_none() || !matches!(self.exprs[other].kind, Ast::Name(_)) {
            return Ok(None);
        }
        let (Some(value), given) = (self.item_kept(made), self.expr(other)?) else {
            return Ok(None);
        };
        let of = self.of(given);
        if of == Type::None {
            return Ok(known[0].map(|_| alone));
        }
        let is_wider = matches!(&of, Type::Union(_)) && self.fitted(given, &value).is_none();
        Ok(is_wider.then_some("other"))
    }

    fn item_kept(&self, made: ExprId) -> Option<Type> {
        self.world.args_as(&self.of(made), classes::DICT)?.last().cloned()
    }

    pub(crate) fn table_of_mapping(&mut self, items: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        if !self.is_mapping(items) {
            return Ok(None);
        }
        let made = self.expr(items)?;
        self.part_of(made, methods::AS_TABLE, Vec::new(), span).map(Some)
    }

    pub(crate) fn is_mapping(&mut self, items: ast::ExprId) -> bool {
        let class = self.object_named(items).and_then(|of| of.class());
        class.is_some_and(|class| self.world.find_method(class, methods::AS_TABLE).is_some())
    }

    pub(super) fn object_named(&mut self, items: ast::ExprId) -> Option<Type> {
        let is_name = match &self.exprs[items].kind {
            Ast::Name(_) | Ast::Attribute(..) | Ast::Subscript(..) => true,
            Ast::Call(call) => self.class_at(call.callee).is_some(),
            _ => false,
        };
        let made = if is_name { self.expr(items).ok()? } else { return None };
        Some(self.of(made))
    }
}
