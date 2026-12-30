use resolve::Bound;
use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, ExprId, FuncId, Type};

use crate::args::Sent;
use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn sent(
        &mut self,
        of: ast::ExprId,
        name: &Name,
        (call, wanted): (&ast::Call, Option<&Type>),
        span: Span,
    ) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Ast::Name(home) = &exprs[of].kind
            && let Some(made) = self.sent_to_name(home, name, (call, wanted), span)?
        {
            return Ok(made);
        }
        if let Ast::Call(inner) = &exprs[of].kind
            && self.is_builtin(inner.callee, "super")
        {
            return self.above(name, call, span);
        }
        if let Some(class) = self.class_written(of) {
            return self.class_call(class, name, call, span);
        }
        if let Some(made) = self.by_template(of, name, call, span)? {
            return Ok(made);
        }
        let made = self.iterating(of)?;
        if &**name == "sort" {
            return self.sort_sent(made, name, call, span);
        }
        self.sent_to(made, name, call, span)
    }

    fn sent_to_name(
        &mut self,
        home: &Name,
        name: &Name,
        (call, wanted): (&ast::Call, Option<&Type>),
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if let Some(unit) = self.module_named(home) {
            return match self.world.member(unit, name) {
                Some(bound) => self.call_bound(bound, (name, call), wanted, span).map(Some),
                None => self.no_member(home, name, span),
            };
        }
        if matches!(self.world.bound(self.scope.unit, home), Some((_, Bound::Module(module))) if &*module == "dataclasses")
            && !self.is_variable(home)
            && let Some(made) = self.data_call(name, call, span)?
        {
            return Ok(Some(made));
        }
        if let Some(class) = self.class_called(home) {
            return self.class_call(class, name, call, span).map(Some);
        }
        if let Some(decl) = self.class_value(home) {
            return self.sent_to_generic(decl, name, (call, wanted), span).map(Some);
        }
        Ok(None)
    }

    fn sort_sent(&mut self, made: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        if !call.args.is_empty() || self.method_of(made, "sorted_order").is_none() {
            return self.sent_to(made, name, call, span);
        }
        self.changeable(made)?;
        let body = self.sorts(made, call, span)?;
        let none = self.literal(&ast::Literal::None, span)?;
        Ok(self.blocked(body, none, span))
    }

    fn sent_to(&mut self, made: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let kind = self.of(made);
        if self.is_open_type(&kind) && self.learn_by_method(made, name, &call.args) {
            return Err(Failed);
        }
        if let Some(class) = kind.class()
            && let Some(at) = self.counted_method(class, name, call)
        {
            let (func, made_args) = self.method_for(class, at, call, span)?;
            self.known_class(&kind, (class, name), func, span)?;
            let sent = Sent { own: Some(made), call, made: made_args };
            return self.invoke(func, sent, span);
        }
        if let Some(done) = self.record_sent(made, name, call, span)? {
            return Ok(done);
        }
        if let Some(done) = self.held_called(made, name, call, span)? {
            return Ok(done);
        }
        let made = self.plain(made)?;
        let kind = self.of(made);
        if let Type::Str | Type::Int | Type::Float = kind {
            return self.library_method(made, name, call, span);
        }
        if matches!(kind, Type::Union(_)) && kind.members().contains(&Type::None) {
            return self.may_be_none(&format!("call `.{name}()`"), made, span);
        }
        self.fail(Code::UnresolvedAttribute, span, format!("`{kind}` has no method `{name}`"))
    }

    fn known_class(
        &mut self,
        of: &Type,
        (class, name): (ClassId, &Name),
        func: FuncId,
        span: Span,
    ) -> Checked<()> {
        let is_open = matches!(of, Type::Class(..)) && self.world.classes[class].is_open;
        if !is_open || !self.is_free(func) {
            return Ok(());
        }
        let text = format!("`{name}` of a {of}, whose object may be of a subclass,");
        self.unsupported(&text, span)
    }

    fn counted_method(&self, class: ClassId, name: &Name, call: &ast::Call) -> Option<(usize, usize)> {
        let found = self.world.find_method(class, name).or_else(|| {
            let count = call.args.len() + call.keywords.len();
            self.world.find_method(class, &format!("{name}__{count}"))
        });
        found.filter(|at| self.world.is_open_to(self.scope.unit, *at))
    }

    fn held_called(
        &mut self,
        own: ExprId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if self.of(own).class().is_none() {
            return Ok(None);
        }
        let Some(held) = self.field(own, name, span)? else {
            return Ok(None);
        };
        let held = self.read(held);
        self.called_value(held, call, span)
    }

    fn library_method(&mut self, own: ExprId, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let of = self.of(own);
        let count = call.args.len() + call.keywords.len();
        let known = [format!("{of}_{name}__{count}"), format!("{of}_{name}")];
        for name in known {
            if self.world.has_library(&name) {
                let func = self.world.library(&name)?;
                let known = self.world.func(func);
                if self.scope.unit == 0
                    && known.has(&self.world.units[known.scope.unit].module.exprs, "inner")
                {
                    break;
                }
                return self.invoke(func, Sent { own: Some(own), call, made: Vec::new() }, span);
            }
        }
        self.fail(Code::UnresolvedAttribute, span, format!("`{of}` has no method `{name}`"))
    }
}
