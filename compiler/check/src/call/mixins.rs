use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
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
            ("update", [items]) if call.keywords.is_empty() => self.poured(made, *items, span),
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
        if !self.object_named(items).is_some_and(|of| self.world.takes_part(&of, "Mapping")) {
            return Ok(None);
        }
        let made = self.expr(items)?;
        self.part_of(made, methods::AS_TABLE, Vec::new(), span).map(Some)
    }

    fn object_named(&mut self, items: ast::ExprId) -> Option<Type> {
        let is_name = matches!(self.exprs[items].kind, Ast::Name(_) | Ast::Attribute(..));
        let made = if is_name { self.expr(items).ok()? } else { return None };
        Some(self.of(made))
    }

    fn poured(&mut self, made: ExprId, items: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        if self.method_of(made, methods::UPDATE_TABLE).is_none() {
            return Ok(None);
        }
        let given = self.expr(items)?;
        let (of, own) = (self.of(given), self.of(made));
        let name = match () {
            () if self.world.args_as(&of, classes::DICT).is_some() => "update_table",
            () if of.class() == own.class() => "update_same",
            () => "update_rows",
        };
        let func = self.method_of(made, name).ok_or(Failed)?;
        let wanted = self
            .world
            .func(func)
            .params
            .as_ref()
            .and_then(|all| all.get(1))
            .map(|one| one.kind.clone())
            .ok_or(Failed)?;
        let Some(given) = self.fitted(given, &wanted) else {
            let text = format!("argument 1 of `update` must be {wanted}, got {of}");
            return self.fail(Code::InvalidArgumentType, self.exprs[items].span, text);
        };
        self.send(func, made, vec![given], span).map(Some)
    }
}
