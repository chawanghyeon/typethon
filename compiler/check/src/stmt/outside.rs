use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, Binary, ExprKind as Ast, Name};
use types::{ExprId, ExprKind, Handler, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::expr::named::NOTES;
use crate::{Checked, Failed};
use declare::kind::narrow::Narrowed;
use declare::name::names::functions;

pub(super) type Ways = Vec<(bool, Narrowed)>;

enum Spot {
    Attribute(Name),
    Item(ExprId),
}

type Place = (ExprId, Spot);

const PYTHONS_OWN: [&str; 23] = [
    "abs",
    "all",
    "any",
    "callable",
    "delattr",
    "dict",
    "divmod",
    "frozenset",
    "hash",
    "iter",
    "list",
    "max",
    "min",
    "next",
    "pow",
    "reversed",
    "setattr",
    "round",
    "set",
    "sorted",
    "sum",
    "tuple",
    "type",
];

impl<'a> FnCx<'_, 'a> {
    fn starts_outside(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::Name(name) => match self.names.get(name) {
                Some(local) => self.is_package(&self.locals[types::syntax::diagnostics::large(local.0)].kind),
                None => self.module_value(name).is_some_and(|at| {
                    let kind = self.world.values[at].kind.as_ref();
                    kind.is_some_and(|kind| self.is_package(kind))
                }),
            },
            Ast::Attribute(of, _) | Ast::Subscript(of, _) => self.starts_outside(*of),
            Ast::Call(call) => {
                self.starts_outside(call.callee)
                    || matches!(&self.exprs[call.callee].kind, Ast::Name(name)
                        if PYTHONS_OWN.contains(&&**name) && call.args.iter().any(|arg| self.starts_outside(*arg)))
            }
            _ => false,
        }
    }

    pub(crate) fn is_outside(&mut self, id: ast::ExprId) -> bool {
        self.starts_outside(id) && {
            let of = self.quiet_type(id);
            self.is_package(&of)
        }
    }

    fn outside_place(&mut self, target: ast::ExprId, out: &mut Vec<StmtKind>) -> Checked<Option<Place>> {
        let exprs = self.exprs;
        let (Ast::Attribute(of, _) | Ast::Subscript(of, _)) = &exprs[target].kind else {
            return Ok(None);
        };
        if !self.is_outside(*of) {
            return Ok(None);
        }
        let made = self.expr(*of)?;
        let own = self.made_first(made, out);
        let spot = match &exprs[target].kind {
            Ast::Subscript(_, key) => {
                let key = self.package_key(*key)?;
                Spot::Item(self.made_first(key, out))
            }
            Ast::Attribute(_, name) => Spot::Attribute(name.clone()),
            _ => return Err(Failed),
        };
        Ok(Some((own, spot)))
    }

    fn put_outside(&mut self, (own, spot): Place, value: ExprId, span: Span) -> Checked<StmtKind> {
        let value = self.as_package(value)?;
        let made = match spot {
            Spot::Attribute(name) => {
                let name = self.text_literal(&name, span);
                self.library(functions::PACKAGE_WRITE, vec![own, name, value], span)
            }
            Spot::Item(key) => self.library(functions::PACKAGE_PUT, vec![own, key, value], span),
        };
        made.map(StmtKind::Expr)
    }

    pub(super) fn set_outside(
        &mut self,
        target: ast::ExprId,
        value: ExprId,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let (mut first, mut out) = (Vec::new(), Vec::new());
        let Some(place) = self.outside_place(target, &mut first)? else {
            return Ok(None);
        };
        let value = self.as_package(value)?;
        let value = self.made_first(value, &mut out);
        out.extend(first);
        out.push(self.put_outside(place, value, self.exprs[target].span)?);
        Ok(Some(out))
    }

    pub(super) fn changed_outside(
        &mut self,
        (to, op, by): (ast::ExprId, Binary, ast::ExprId),
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let mut out = Vec::new();
        let Some((own, spot)) = self.outside_place(to, &mut out)? else {
            return Ok(None);
        };
        let read = match &spot {
            Spot::Attribute(name) => self.package_attribute(own, name, span)?,
            Spot::Item(key) => self.item_at(own, *key, span)?,
        };
        let by = self.expr(by)?;
        let made = self.package_combined((op, true), (read, by), span)?;
        out.push(self.put_outside((own, spot), made, span)?);
        Ok(Some(out))
    }

    pub(crate) fn builtin_outside(
        &mut self,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let is_asked = matches!(&**name, "getattr" | "hasattr" | "isinstance");
        if !is_asked && !PYTHONS_OWN.contains(&&**name) || !self.asks_outside(name, call) {
            return Ok(None);
        }
        if !is_asked {
            let own = self.pythons_own(name, span)?;
            return self.package_called(own, call, span).map(Some);
        }
        let helper = match (&**name, call.args.len()) {
            ("getattr", 3) => functions::PACKAGE_FIND,
            ("hasattr", 2) => functions::PACKAGE_HAS,
            ("isinstance", 2) => functions::PACKAGE_IS_A,
            ("getattr", 2) => {
                let own = self.pythons_own(name, span)?;
                return self.package_called(own, call, span).map(Some);
            }
            _ => return Ok(None),
        };
        let mut args = Vec::new();
        for id in &call.args {
            args.push(self.class_or_given(*id)?);
        }
        self.library(helper, args, span).map(Some)
    }

    fn asks_outside(&mut self, name: &Name, call: &ast::Call) -> bool {
        call.args.iter().any(|arg| self.is_outside(*arg)) || self.asks_error(name, call)
    }

    fn asks_error(&mut self, name: &Name, call: &ast::Call) -> bool {
        let (of, field) = match (&**name, call.args.as_slice()) {
            ("getattr", [of, field, _]) | ("hasattr", [of, field]) => (*of, *field),
            _ => return false,
        };
        let is_known = self.literal_text(field).is_some_and(|field| field == NOTES);
        if is_known || self.world.input.is_program || self.exprs[of].name().is_none() {
            return false;
        }
        let of = self.quiet_type(of);
        self.is_error(&of).unwrap_or(false)
    }

    pub(crate) fn pythons_own(&mut self, name: &str, span: Span) -> Checked<ExprId> {
        let args = ["builtins", "builtins", name].map(|text| self.text_literal(text, span));
        self.library(functions::PACKAGE_PART, args.to_vec(), span)
    }

    fn class_or_given(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let Ast::Tuple(all) = &self.exprs[id].kind else {
            return self.package_given(id);
        };
        let mut parts = Vec::new();
        for one in all {
            parts.push(self.class_or_given(*one)?);
        }
        self.package_tuple(parts, self.exprs[id].span)
    }

    pub(crate) fn python_class(&mut self, id: ast::ExprId) -> Checked<Option<ExprId>> {
        if let Some(made) = self.class_given(id)? {
            return Ok(Some(made));
        }
        let Ast::Name(name) = &self.exprs[id].kind else {
            return Ok(None);
        };
        let is_class = self.is_unhidden(name) && self.class_at(id).is_some()
            || matches!(&**name, "int" | "float" | "str" | "bool") && self.is_builtin(id, name);
        if is_class { self.pythons_own(name, self.exprs[id].span).map(Some) } else { Ok(None) }
    }

    pub(super) fn handlers(
        &mut self,
        (tried, left): (&'a [ast::Stmt], &'a [ast::Handler]),
        before: &Narrowed,
        ways: &mut Ways,
    ) -> Checked<Vec<Handler>> {
        let mut made = Vec::new();
        for (at, handler) in left.iter().enumerate() {
            self.reached = true;
            self.narrowed.clone_from(before);
            let classes = handler.class.map(|class| self.each_class(class)).unwrap_or_default();
            if classes.iter().any(|id| self.is_outside(*id)) {
                let rest = (tried, &left[at + 1..]);
                let own = self.outside_handler((handler, &classes), rest, (before, ways));
                made.push(own);
                break;
            }
            made.push(self.handler(tried, handler));
            ways.push((self.reached, self.narrowed.clone()));
        }
        made.into_iter().collect()
    }

    fn outside_handler(
        &mut self,
        (handler, classes): (&'a ast::Handler, &[ast::ExprId]),
        rest: (&'a [ast::Stmt], &'a [ast::Handler]),
        (before, ways): (&Narrowed, &mut Ways),
    ) -> Checked<Handler> {
        let span = handler.span;
        let base = self.error_class()?;
        let of = self.world.type_of(base);
        let is_wholly = classes.iter().all(|id| self.is_outside(*id));
        let caught =
            if is_wholly { self.hidden(of.clone(), span) } else { self.caught_as(handler, of.clone()) };
        let mut test = self.truth_of(false, span);
        for id in classes {
            let error = self.local_read(caught, span);
            let hit = if self.is_outside(*id) {
                let class = self.expr(*id)?;
                self.library(functions::PACKAGE_CATCHES, vec![error, class], span)?
            } else {
                let class = self.named_error(*id)?;
                self.add(ExprKind::IsClass(error, class), Type::Bool, span)
            };
            test = self.add(ExprKind::Or(test, hit), Type::Bool, span);
        }
        let body = if is_wholly { self.held_outside(handler, caught) } else { self.handles(handler, caught) };
        ways.push((self.reached, self.narrowed.clone()));
        let again = vec![Stmt { kind: StmtKind::RaiseAgain(caught), span }];
        let other = if rest.1.is_empty() {
            again
        } else {
            let handlers = self.handlers(rest, before, ways)?;
            vec![Stmt { kind: StmtKind::Try(again, handlers, Vec::new()), span }]
        };
        let body = vec![Stmt { kind: StmtKind::If(test, body?, other), span }];
        Ok(Handler { classes: vec![base], caught, body })
    }

    fn held_outside(&mut self, handler: &'a ast::Handler, caught: LocalId) -> Checked<Vec<Stmt>> {
        let Some(name) = &handler.name else {
            return self.handled((handler, caught), (caught, Vec::new()));
        };
        let error = self.local_read(caught, handler.span);
        let made = self.library(functions::PACKAGE_ERROR, vec![error], handler.span)?;
        let held = self.local(name, self.of(made), handler.span);
        let first = Stmt { kind: StmtKind::Set(held, made), span: handler.span };
        self.handled((handler, caught), (held, vec![first]))
    }

    pub(super) fn thrown_outside(
        &mut self,
        made: ExprId,
        cause: Option<ast::ExprId>,
        span: Span,
    ) -> Checked<ExprId> {
        let Some(cause) = cause else {
            return self.library(functions::PACKAGE_THROWN, vec![made], span);
        };
        let cause = self.error_at(cause, span)?;
        let of = self.of(cause);
        let cause = if self.is_error(&of)? {
            self.library(functions::PACKAGE_ERROR, vec![cause], span)?
        } else {
            self.as_package(cause)?
        };
        self.library(functions::PACKAGE_THROWN_FROM, vec![made, cause], span)
    }
}
