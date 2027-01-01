use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, Binary, ExprKind as Ast, Name, StmtKind as Written};
use types::{ExprId, StmtKind};

use crate::context::FnCx;
use crate::funcs::has;
use crate::stores::Given;
use crate::world::in_program;
use crate::{Checked, Failed};

pub(crate) struct ClassDecl<'a> {
    pub(crate) unit: usize,
    pub(crate) decl: &'a ast::Class,
    pub(crate) is_open: bool,
    setters: Vec<usize>,
}

impl ClassDecl<'_> {
    pub(crate) fn in_program(&self) -> bool {
        in_program(self.unit)
    }
}

type Property<'a> = (ast::ExprId, &'a Name, (ExprId, types::FuncId));

pub(crate) fn setter(name: &str) -> Name {
    format!("{name}=").into()
}

impl<'a> ClassDecl<'a> {
    pub(crate) fn new(unit: usize, exprs: &ast::Exprs, decl: &'a ast::Class) -> Self {
        let sets = |(_, stmt): &(usize, &ast::Stmt)| matches!(&stmt.kind, Written::Function(f) if has(exprs, &f.decorators, "setter"));
        let setters = decl.body.iter().enumerate().filter(sets).map(|(at, _)| at).collect();
        Self { unit, decl, is_open: false, setters }
    }

    pub(crate) fn method(&self, name: &str) -> Option<(usize, &'a ast::Function, Span)> {
        let (name, sets) = name.strip_suffix('=').map_or((name, false), |name| (name, true));
        self.decl.body.iter().enumerate().find_map(|(at, stmt)| match &stmt.kind {
            Written::Function(f) if *f.name == *name && self.setters.contains(&at) == sets => {
                Some((at, f, stmt.span))
            }
            _ => None,
        })
    }

    pub(crate) fn method_names(&self) -> Vec<Name> {
        let named = |(at, stmt): (usize, &ast::Stmt)| match &stmt.kind {
            Written::Function(f) if self.setters.contains(&at) => Some(setter(&f.name)),
            Written::Function(f) => Some(f.name.clone()),
            _ => None,
        };
        self.decl.body.iter().enumerate().filter_map(named).collect()
    }

    pub(crate) fn method_name(&self, at: usize, name: &Name) -> Name {
        if self.setters.contains(&at) { setter(name) } else { name.clone() }
    }
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn made_first(&mut self, value: ExprId, out: &mut Vec<StmtKind>) -> ExprId {
        let (local, read) = self.kept(value);
        out.push(StmtKind::Set(local, value));
        read
    }

    pub(crate) fn set_property(
        &mut self,
        target: ast::ExprId,
        given: &Given,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let Some((of, _, (own, func))) = self.property_set(target)? else {
            return Ok(None);
        };
        let mut out = Vec::new();
        let made = if self.runs(of) { self.made_first(given.made, &mut out) } else { given.made };
        let given = Given { made, written: given.written, at: given.at };
        out.push(self.sent_to_setter((own, func), target, &given)?);
        Ok(Some(out))
    }

    fn sent_to_setter(
        &mut self,
        (own, func): (ExprId, types::FuncId),
        target: ast::ExprId,
        given: &Given,
    ) -> Checked<StmtKind> {
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let [_, param] = params.as_slice() else {
            return Err(Failed);
        };
        let shown = self.world.text(self.scope.unit, target).into();
        let made = self.fits(&shown, &param.kind, given)?;
        self.send(func, own, vec![made], self.exprs[target].span).map(StmtKind::Expr)
    }

    fn property_set(&mut self, target: ast::ExprId) -> Checked<Option<Property<'a>>> {
        let Ast::Attribute(of, name) = &self.exprs[target].kind else {
            return Ok(None);
        };
        Ok(self.setter(*of, name)?.map(|set| (*of, name, set)))
    }

    pub(crate) fn setter(
        &mut self,
        of: ast::ExprId,
        name: &Name,
    ) -> Checked<Option<(ExprId, types::FuncId)>> {
        let sets = setter(name);
        if !self.world.class_decls.iter().any(|class| class.method(&sets).is_some()) {
            return Ok(None);
        }
        let own = self.expr(of)?;
        let class = self.of(own).class();
        let home =
            |name: &Name| class.and_then(|class| self.world.find_method(class, name)).map(|(home, _)| home);
        if home(&sets) != home(name) {
            return Ok(None);
        }
        Ok(self.method_of(own, &sets).map(|func| (own, func)))
    }

    pub(crate) fn property_changed(
        &mut self,
        (to, op, by): (ast::ExprId, Binary, ast::ExprId),
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let Some((_, name, (own, func))) = self.property_set(to)? else {
            return Ok(None);
        };
        let (local, own_read) = self.lent(own);
        let mut out = vec![self.starts(local, own)];
        let read = self.part_of(own_read, name, Vec::new(), self.exprs[to].span)?;
        let kept = self.made_first(read, &mut out);
        let made = self.updated(op, (kept, by), &mut out, span)?;
        let given = Given { made: made.unwrap_or(kept), written: by, at: None };
        out.push(self.sent_to_setter((own_read, func), to, &given)?);
        Ok(Some(out))
    }
}
