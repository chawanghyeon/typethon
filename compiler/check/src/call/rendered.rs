use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal};
use types::{ExprId, ExprKind, FuncId, Type};

use crate::call::args::Sent;
use crate::context::FnCx;
use crate::expr::templates::{Filling, Kept};
use crate::{Checked, Failed};

const RENDERED: &str = "rendered";
const HANDLED: &str = "handled";
const TEMPLATE: &str = "msg";
const ERROR: &str = "exc_info";
const SHOWN: &str = "call it in the `except` block, or hand the exception on and show that one";
const PASSED: &str = "call it in the `except` block, or pass the exception on, as `exc_info=e`";

pub(crate) struct Rendered {
    pub(crate) func: FuncId,
    pub(crate) own: Option<ExprId>,
    pub(crate) asked: Option<FuncId>,
}

impl FnCx<'_, '_> {
    pub(super) fn about_handler(
        &mut self,
        (unit, at): (usize, usize),
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if self.has_mark((unit, at), HANDLED) {
            let picked = self.variant((unit, at), call, false).unwrap_or(at);
            let func = self.world.plain(unit, picked)?;
            let Some(error) = self.handled_error(span)? else {
                return self.no_handler(call, SHOWN, span);
            };
            let args = [&[call.callee], call.args.as_slice()].concat();
            let call = ast::Call { callee: call.callee, args, keywords: call.keywords.clone() };
            let sent = Sent { own: None, call: &call, made: vec![Some(error)] };
            return self.invoke(func, sent, span).map(Some);
        }
        if !self.has_mark((unit, at), RENDERED) {
            return Ok(None);
        }
        let asked = format!("{}__asked", self.world.units[unit].found.functions[at].0.name);
        let functions = &self.world.units[unit].found.functions;
        let asked = functions.iter().position(|(decl, _)| *decl.name == *asked);
        let asked = asked.map(|at| self.world.plain(unit, at)).transpose()?;
        let func = self.world.plain(unit, at)?;
        self.rendered(&Rendered { func, own: None, asked }, call, span).map(Some)
    }

    pub(super) fn is_rendered(&self, func: FuncId) -> bool {
        let func = self.world.func(func);
        func.has(&self.world.units[func.scope.unit].module.exprs, RENDERED)
    }

    fn handled_error(&mut self, span: Span) -> Checked<Option<ExprId>> {
        let Some(caught) = self.caught.last().copied() else { return Ok(None) };
        let base = self.world.error_type()?;
        let read = self.local_read(caught, span);
        self.fitted(read, &base).ok_or(Failed).map(Some)
    }

    fn no_handler<T>(&mut self, call: &ast::Call, help: &str, span: Span) -> Checked<T> {
        let shown = self.world.text(self.scope.unit, call.callee);
        let text = format!(
            "`{shown}` shows the exception of the `except` block it stands in, and it stands in none"
        );
        let fix = Fix::help(help);
        self.fail_with(Code::InvalidCall, span, text, fix)
    }

    pub(super) fn rendered(&mut self, to: &Rendered, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let Some(decl) = self.world.func(to.func).decl else { return Err(Failed) };
        let found = decl.params.iter().position(|param| &*param.name == TEMPLATE);
        let at = found.unwrap_or(0) - usize::from(to.own.is_some());
        let usual = decl.params.iter().find(|param| &*param.name == ERROR).and_then(|param| param.default);
        let exprs = &self.world.units[self.world.func(to.func).scope.unit].module.exprs;
        let is_true =
            |exprs: &ast::Exprs, id: ast::ExprId| matches!(exprs[id].kind, Ast::Literal(Literal::Bool(true)));
        let written = call.keywords.iter().find(|word| word.name.as_deref() == Some(ERROR));
        let shows = match written {
            Some(word) => is_true(self.exprs, word.value),
            None => usual.is_some_and(|id| is_true(exprs, id)),
        };
        if shows && self.caught.is_empty() {
            return self.no_handler(call, PASSED, span);
        }
        let Some((template, values)) = call.args.get(at..).and_then(<[_]>::split_first) else {
            return self.fail(Code::InvalidCall, span, "a log call takes the message as its first text");
        };
        let mut kept = Kept::new();
        let own = to.own.map(|own| {
            let (local, read) = self.lent(own);
            kept.push((local, own));
            read
        });
        let (mut more, text, shown) = self.message(*template, values, span)?;
        kept.append(&mut more);
        let none = self.literal(&Literal::None, span)?;
        let error = self.handled_error(span)?.unwrap_or(none);
        let args = [&call.args[..at], &[*template; 3]].concat();
        let sent = ast::Call { callee: call.callee, args, keywords: call.keywords.clone() };
        let mut made = vec![None; at];
        made.extend([Some(text), Some(shown.unwrap_or(none)), Some(error)]);
        let mut whole = self.invoke(to.func, Sent { own, call: &sent, made }, span)?;
        let is_free =
            |word: &ast::Keyword| matches!(self.exprs[word.value].kind, Ast::Literal(_) | Ast::Name(_));
        if let Some(asked) = to.asked.filter(|_| call.keywords.iter().all(is_free)) {
            let empty = ast::Call { callee: call.callee, args: Vec::new(), keywords: Vec::new() };
            let test = self.invoke(asked, Sent { own, call: &empty, made: Vec::new() }, span)?;
            whole = self.add(ExprKind::Choice(test, whole, none), Type::None, span);
        }
        Ok(self.after_all(kept, whole, span))
    }

    fn message(
        &mut self,
        template: ast::ExprId,
        values: &[ast::ExprId],
        span: Span,
    ) -> Checked<(Kept, ExprId, Option<ExprId>)> {
        if values.is_empty() {
            let text = self.text_of(template)?;
            return Ok((Kept::new(), text, None));
        }
        let filling = match values {
            [only] if matches!(self.exprs[*only].kind, Ast::Dict(_)) => Filling::One(*only),
            [only] if self.literal_text(template).is_some_and(|text| text.contains("%(")) => {
                Filling::One(*only)
            }
            _ => Filling::Row(values),
        };
        if let Some(text) = self.literal_text(template) {
            let (kept, made) = self.percented(&text, &filling, span)?;
            let shown = self.text_literal(&text, span);
            return Ok((kept, made, Some(shown)));
        }
        let whole = self.text_of(template)?;
        let (local, read) = self.lent(whole);
        let (mut more, text) = self.percented_while_running(read, &filling, span)?;
        let mut kept = vec![(local, whole)];
        kept.append(&mut more);
        let shown = self.local_read(local, span);
        Ok((kept, text, Some(shown)))
    }
}
