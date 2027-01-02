use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Binary, ExprKind as Ast, Name};
use types::{ExprId, StmtKind};

use crate::context::FnCx;
use crate::stmt::stores::Given;
use crate::{Checked, Failed};
use declare::class::setters::setter;
use resolve::Bound;

type Property<'a> = (ast::ExprId, &'a Name, (ExprId, types::FuncId));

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
            return self.open_set(target, given).map(|stored| stored.map(|one| vec![one]));
        };
        let mut out = Vec::new();
        let made = if self.runs(of) { self.made_first(given.made, &mut out) } else { given.made };
        let given = Given { made, written: given.written, at: given.at };
        out.push(self.sent_to_setter((own, func), target, &given)?);
        Ok(Some(out))
    }

    pub(crate) fn class_set(
        &mut self,
        target: ast::ExprId,
        value: ast::ExprId,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let given = self.class_at(value);
        if given.is_none() && !matches!(self.exprs[value].kind, Ast::Lambda(_)) {
            return Ok(None);
        }
        let Some((_, _, (own, func))) = self.property_set(target)? else { return Ok(None) };
        let Some((class, decl)) = self.class_taken(func) else { return Ok(None) };
        if given != Some(decl) {
            return self.takes_one_class(target, &class, value);
        }
        let span = self.exprs[value].span;
        let none = self.literal(&ast::Literal::None, span)?;
        Ok(Some(vec![self.send(func, own, vec![none], span).map(StmtKind::Expr)?]))
    }

    fn class_taken(&self, func: types::FuncId) -> Option<(Name, usize)> {
        let set = self.world.func(func);
        let unit = set.scope.unit;
        let wanted = self.takes_classes(unit, set.decl?.params.last()?.annotation)?;
        let exprs = &self.world.units[unit].module.exprs;
        let Ast::Subscript(_, wanted) = exprs[wanted].kind else { return None };
        let wanted = exprs[wanted].name()?;
        Some((wanted.clone(), self.world.class_named(unit, wanted)?))
    }

    fn takes_one_class<T>(&mut self, target: ast::ExprId, class: &Name, value: ast::ExprId) -> Checked<T> {
        let shown = self.world.text(self.scope.unit, target);
        let text = format!("`{shown}` takes the class `{class}` alone");
        self.fail(Code::InvalidAssignment, self.exprs[value].span, text)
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
        if let Some((class, _)) = self.class_taken(func) {
            return self.takes_one_class(target, &class, given.written);
        }
        let shown = self.world.text(self.scope.unit, target).into();
        let made = self.fits(&shown, &param.kind, given)?;
        self.send(func, own, vec![made], self.exprs[target].span).map(StmtKind::Expr)
    }

    fn property_set(&mut self, target: ast::ExprId) -> Checked<Option<Property<'a>>> {
        let Ast::Attribute(of, name) = &self.exprs[target].kind else {
            return Ok(None);
        };
        if let Some((_, Bound::Function(_))) = self.of_module(*of, name) {
            let span = self.exprs[target].span;
            let text =
                format!("`{}` is worked out where it is read", self.world.text(self.scope.unit, target));
            let help = "hand the other value to the functions that use it, as a parameter of theirs";
            return self.fail_with(Code::InvalidAssignment, span, text, Fix::help(help));
        }
        Ok(self.setter(*of, name)?.map(|set| (*of, name, set)))
    }

    pub(crate) fn setter(
        &mut self,
        of: ast::ExprId,
        name: &Name,
    ) -> Checked<Option<(ExprId, types::FuncId)>> {
        let sets = setter(name);
        if !self
            .world
            .class_decls
            .iter()
            .any(|class: &declare::class::setters::ClassDecl| class.method(&sets).is_some())
        {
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
            return self.open_changed((to, op, by), span);
        };
        let (local, own_read) = self.lent(own);
        let mut out = vec![self.starts(local, own)];
        let read = self.part_of(own_read, name, Vec::new(), self.exprs[to].span)?;
        let given = self.updated_part(read, (op, by), &mut out, span)?;
        out.push(self.sent_to_setter((own_read, func), to, &given)?);
        Ok(Some(out))
    }

    pub(crate) fn updated_part(
        &mut self,
        read: ExprId,
        (op, by): (Binary, ast::ExprId),
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<Given> {
        let kept = self.made_first(read, out);
        let made = self.updated(op, (kept, by), out, span)?;
        Ok(Given { made: made.unwrap_or(kept), written: by, at: None })
    }
}
