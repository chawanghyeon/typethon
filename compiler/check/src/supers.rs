use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Name, StmtKind as Ast};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::args::Sent;
use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    fn base_here(&mut self, span: Span) -> Checked<ClassId> {
        let home = self.world.func(self.id).home;
        let own = self.scope.own.as_ref().and_then(Type::class);
        let (Some(home), Some(mut at)) = (home, own) else {
            return self.fail(Code::InvalidCall, span, "`super()` stands only in a method");
        };
        loop {
            let above = self.world.classes[at].base;
            let is_home = self.world.infos[large(at.0)].decl == home;
            match above {
                Some(above) if is_home => return Ok(above),
                Some(above) => at = above,
                None => return self.fail(Code::InvalidCall, span, "this class has no base of the program"),
            }
        }
    }

    pub(crate) fn above(&mut self, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let base = self.base_here(span)?;
        let own = self.scope.own.as_ref().and_then(Type::class).ok_or(Failed)?;
        if &**name == "__init__" {
            return self.unsupported("`super().__init__()` inside an expression", span);
        }
        let at = match self.next_method(own, name) {
            Some(at) => at,
            None => self.known_method(base, name, span)?,
        };
        let func = self.world.method_at(own, at, Vec::new())?;
        let own = self.own_name().ok_or(Failed)?;
        let made = self.named(&own, span)?;
        self.invoke(func, Sent { own: Some(made), call, made: Vec::new() }, span)
    }

    fn next_method(&self, own: ClassId, name: &Name) -> Option<(usize, usize)> {
        let home = self.world.func(self.id).home?;
        let lineage = self.world.lineage(self.world.infos[large(own.0)].decl);
        let after = lineage.into_iter().skip_while(|decl| *decl != home).skip(1);
        after
            .map(|decl| (decl, self.world.class_decls[decl].method(name)))
            .find_map(|(decl, found)| found.map(|(at, ..)| (decl, at)))
    }

    fn own_name(&self) -> Option<Name> {
        let decl = self.world.func(self.id).decl?;
        decl.params.first().map(|param| param.name.clone())
    }

    pub(crate) fn super_init(
        &mut self,
        id: ast::ExprId,
        span: Span,
    ) -> Checked<Option<Vec<types::StmtKind>>> {
        let exprs = self.exprs;
        let ast::ExprKind::Call(call) = &exprs[id].kind else {
            return Ok(None);
        };
        let is_it = match &exprs[call.callee].kind {
            ast::ExprKind::Attribute(of, name) if &**name == "__init__" => {
                matches!(&exprs[*of].kind, ast::ExprKind::Call(inner) if self.is_builtin(inner.callee, "super"))
            }
            _ => false,
        };
        if !is_it {
            return Ok(None);
        }
        let base = self.base_here(span)?;
        let Some(init) = self.world.method(base, "__init__") else {
            return if call.args.is_empty() { Ok(Some(Vec::new())) } else { Err(Failed) };
        };
        let boxed = if self.takes_anything(base) {
            let given = self.all(&call.args, Self::expr)?;
            self.made_error(base, given, span)?
        } else {
            self.invoke(init, Sent { own: None, call, made: Vec::new() }, span)?
        };
        let made = match self.tree[boxed].kind {
            ExprKind::Into(made) => made,
            _ => boxed,
        };
        let own = self.own_name().ok_or(Failed)?;
        let own = self.named(&own, span)?;
        let (local, read) = self.kept(made);
        let mut out = vec![types::StmtKind::Set(local, made)];
        for (at, field) in self.world.classes[base].fields.clone().into_iter().enumerate() {
            let from = self.add(ExprKind::Field(read, at), field.kind.clone(), span);
            let into = self.add(ExprKind::Field(own, at), field.kind, span);
            out.push(types::StmtKind::Store(into, from));
        }
        Ok(Some(out))
    }

    pub(crate) fn class_constant(&mut self, class: ClassId, name: &Name) -> Option<ExprId> {
        let mut at = Some(class);
        while let Some(id) = at {
            let decl = &self.world.class_decls[self.world.infos[large(id.0)].decl];
            let (unit, exprs) = (decl.unit, &self.world.units[decl.unit].module.exprs);
            let is_it =
                |target: &ast::ExprId| matches!(&exprs[*target].kind, ast::ExprKind::Name(n) if n == name);
            let found = decl.decl.body.iter().find_map(|stmt| match &stmt.kind {
                Ast::Assign(targets, value) if targets.iter().any(is_it) => Some(*value),
                Ast::Annotated { target, value: Some(value), .. } if is_it(target) => Some(*value),
                _ => None,
            });
            if let Some(value) = found {
                let outer = (self.scope.unit, self.exprs);
                (self.scope.unit, self.exprs) = (unit, exprs);
                let made = self.expr(value).ok();
                (self.scope.unit, self.exprs) = outer;
                return made;
            }
            at = self.world.classes[id].base;
        }
        None
    }
}
