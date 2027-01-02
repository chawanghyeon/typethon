use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, Binary, ExprKind as Ast};
use types::{ExprId, ExprKind, FuncId, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::stores::Given;
use crate::{Checked, Failed};
use declare::name::names::methods;
use declare::world::in_program;
use resolve::Bound;

const DICT: &str = "__dict__";
const GETATTR: &str = "__getattr__";
const SETATTR: &str = "__setattr__";

struct Open {
    read: FuncId,
    has: FuncId,
    own: Option<ExprId>,
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn is_open(&mut self, own: ExprId) -> bool {
        self.open_method(own, GETATTR).is_some()
    }

    fn open_method(&mut self, own: ExprId, name: &str) -> Option<FuncId> {
        let has_any = self.world.class_decls.iter().any(|class| class.method(name).is_some());
        if has_any && self.scope.in_program() { self.method_of(own, name) } else { None }
    }

    pub(super) fn open_read(&mut self, own: ExprId, name: &str, span: Span) -> Checked<Option<ExprId>> {
        let Some(func) = self.open_method(own, GETATTR) else {
            return Ok(None);
        };
        if let Some(whole) = self.open_method(own, DICT).filter(|_| name == DICT) {
            return self.send(whole, own, Vec::new(), span).map(Some);
        }
        let name = self.text_literal(name, span);
        self.send(func, own, vec![name], span).map(Some)
    }

    pub(crate) fn open_whole(&mut self, call: &ast::Call, span: Span) -> Checked<Option<ExprId>> {
        let [of] = call.args[..] else { return Ok(None) };
        let has_any = self.world.class_decls.iter().any(|class| class.method(DICT).is_some());
        if !has_any || !call.keywords.is_empty() || !self.scope.in_program() {
            return Ok(None);
        }
        let made = self.expr(of)?;
        self.open_read(made, DICT, span)
    }

    pub(super) fn open_by_name(
        &mut self,
        how: &str,
        args: &[ast::ExprId],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let (Some(of), Some(name)) = (args.first(), args.get(1)) else {
            return Ok(None);
        };
        let Some(open) = self.open_named(*of)? else {
            return Ok(None);
        };
        let name = self.expected(*name, Some(&Type::Str))?;
        let name = self.fitted(name, &Type::Str).ok_or(Failed)?;
        if how == "hasattr" {
            return self.asked_open(open.has, open.own, name, span).map(Some);
        }
        let Some(other) = args.get(2) else {
            return self.asked_open(open.read, open.own, name, span).map(Some);
        };
        let (local, name_read) = self.lent(name);
        let own = open.own.map(|made| (self.lent(made), made));
        let own_read = own.map(|((_, read), _)| read);
        let test = self.asked_open(open.has, own_read, name_read, span)?;
        let found = self.asked_open(open.read, own_read, name_read, span)?;
        let of = self.of(found);
        let other = self.expected(*other, Some(&of))?;
        let kind = if self.world.fits(&of, &self.of(other)) { of } else { Type::union([of, self.of(other)]) };
        let found = self.fitted(found, &kind).ok_or(Failed)?;
        let other = self.fitted(other, &kind).ok_or(Failed)?;
        let (rest, rest_read) = self.kept(other);
        let whole = self.add(ExprKind::Choice(test, found, rest_read), kind, span);
        let mut first: Vec<StmtKind> =
            own.map(|((own, _), made)| self.starts(own, made)).into_iter().collect();
        first.extend([self.starts(local, name), StmtKind::Set(rest, other)]);
        Ok(Some(self.blocked(first, whole, span)))
    }

    fn open_named(&mut self, of: ast::ExprId) -> Checked<Option<Open>> {
        if let Some(home) = self.module_written(of) {
            let named = |name: &str| match self.world.units[home].found.bound(name) {
                Some(Bound::Function(at)) if !in_program(home) => Some(*at),
                _ => None,
            };
            let (Some(read), Some(has)) = (named(GETATTR), named(methods::CONTAINS)) else {
                return Ok(None);
            };
            let [read, has] = [self.world.plain(home, read)?, self.world.plain(home, has)?];
            return Ok(Some(Open { read, has, own: None }));
        }
        let made = self.expr(of)?;
        let Some(read) = self.open_method(made, GETATTR) else {
            return Ok(None);
        };
        let has = self.method_of(made, methods::CONTAINS).ok_or(Failed)?;
        Ok(Some(Open { read, has, own: Some(made) }))
    }

    fn asked_open(&mut self, func: FuncId, own: Option<ExprId>, name: ExprId, span: Span) -> Checked<ExprId> {
        if let Some(own) = own {
            return self.send(func, own, vec![name], span);
        }
        let result = self.result_of(func, span)?;
        Ok(self.called((func, false), vec![name], result, span))
    }

    fn open_store(&mut self, own: ExprId, name: ExprId, given: &Given) -> Checked<Option<StmtKind>> {
        let Some(func) = self.open_method(own, SETATTR) else {
            return Ok(None);
        };
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let kind = params.last().ok_or(Failed)?.kind.clone();
        let made = self.fits(&"value".into(), &kind, given)?;
        let span = self.exprs[given.written].span;
        self.send(func, own, vec![name, made], span).map(|sent| Some(StmtKind::Expr(sent)))
    }

    fn open_place(&mut self, target: ast::ExprId) -> Checked<Option<(ExprId, &'a ast::Name)>> {
        let Ast::Attribute(of, name) = &self.exprs[target].kind else {
            return Ok(None);
        };
        if !self.world.class_decls.iter().any(|class| class.method(SETATTR).is_some()) {
            return Ok(None);
        }
        let own = self.expr(*of)?;
        Ok(self.open_method(own, SETATTR).map(|_| (own, name)))
    }

    pub(crate) fn open_set(&mut self, target: ast::ExprId, given: &Given) -> Checked<Option<StmtKind>> {
        let Some((own, name)) = self.open_place(target)? else { return Ok(None) };
        let name = self.text_literal(name, self.exprs[target].span);
        self.open_store(own, name, given)
    }

    pub(super) fn open_set_by_name(
        &mut self,
        (own, name): (ExprId, ast::ExprId),
        given: &Given,
    ) -> Checked<Option<Vec<StmtKind>>> {
        if self.open_method(own, SETATTR).is_none() {
            return Ok(None);
        }
        let name = self.expected(name, Some(&Type::Str))?;
        let name = self.fitted(name, &Type::Str).ok_or(Failed)?;
        self.open_store(own, name, given).map(|stored| stored.map(|one| vec![one]))
    }

    pub(crate) fn open_changed(
        &mut self,
        (to, op, by): (ast::ExprId, Binary, ast::ExprId),
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let Some((own, name)) = self.open_place(to)? else { return Ok(None) };
        let mut out = Vec::new();
        let read = self.attribute_of(own, name, self.exprs[to].span)?;
        let given = self.updated_part(read, (op, by), &mut out, span)?;
        let name = self.text_literal(name, span);
        out.extend(self.open_store(own, name, &given)?);
        Ok(Some(out))
    }
}
