use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Name, StmtKind as Ast};
use types::{ClassId, ExprId, ExprKind, FuncId, Type};

use crate::args::Sent;
use crate::context::FnCx;
use crate::world::World;
use crate::{Checked, Failed};

fn starts_above(exprs: &ast::Exprs, stmt: &ast::Stmt) -> bool {
    let Ast::Expr(id) = &stmt.kind else {
        return false;
    };
    let called = |id: ast::ExprId| match &exprs[id].kind {
        ast::ExprKind::Call(call) => Some(call.callee),
        _ => None,
    };
    match called(*id).map(|callee| &exprs[callee].kind) {
        Some(ast::ExprKind::Attribute(of, name)) => {
            let is_super = |callee: ast::ExprId| matches!(&exprs[callee].kind, ast::ExprKind::Name(n) if &**n == "super");
            let is_named = matches!(&exprs[*of].kind, ast::ExprKind::Name(_));
            &**name == "__init__" && (is_named || called(*of).is_some_and(is_super))
        }
        _ => false,
    }
}

impl World<'_> {
    pub(crate) fn is_told(&self, class: ClassId) -> bool {
        let Some(base) = self.library_class("BaseException") else {
            return false;
        };
        let Some((home, _)) = self.find_method(class, "__init__").filter(|(home, _)| *home != base) else {
            return false;
        };
        let decl = &self.class_decls[home];
        let Some((_, init, _)) = decl.method("__init__").filter(|_| self.lineage(home).contains(&base))
        else {
            return false;
        };
        let mut at = Some(class);
        while let Some(id) = at.filter(|id| self.infos[large(id.0)].decl != home) {
            at = self.classes[id].base;
        }
        let above = at.and_then(|id| self.classes[id].base);
        let exprs = &self.units[decl.unit].module.exprs;
        !init.body.iter().any(|stmt| starts_above(exprs, stmt))
            || above.is_some_and(|above| self.is_told(above))
    }
}

impl FnCx<'_, '_> {
    fn class_here(&self) -> Option<ClassId> {
        let home = self.world.func(self.id).home?;
        let mut at = self.scope.own.as_ref().and_then(Type::class)?;
        while self.world.infos[large(at.0)].decl != home {
            at = self.world.classes[at].base?;
        }
        Some(at)
    }

    fn base_here(&mut self, span: Span) -> Checked<ClassId> {
        if self.world.func(self.id).home.is_none() || self.scope.own.is_none() {
            return self.fail(Code::InvalidCall, span, "`super()` stands only in a method");
        }
        match self.class_here().and_then(|at| self.world.classes[at].base) {
            Some(above) => Ok(above),
            None => self.fail(Code::InvalidCall, span, "this class has no base of the program"),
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

    fn told_above(&mut self, init: FuncId, base: ClassId, span: Span) -> Checked<()> {
        let home = self.world.func(init).home;
        let is_program = home.is_some_and(|home| self.world.class_decls[home].unit == 0);
        if is_program && self.world.func(init).is_told {
            let own = self.own_name().ok_or(Failed)?;
            let own = self.named(&own, span)?;
            let fields = self.world.classes[base].fields.iter().take(2).map(|field| field.kind.clone());
            let fields: Vec<Type> = fields.collect();
            self.told = self.fields_of(own, &fields, span).try_into().ok();
        }
        Ok(())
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
        let Some(call) = self.asks_base(call) else {
            return Ok(None);
        };
        let own = self.class_here();
        if call.args.is_empty() && own.is_some_and(|own| self.world.classes[own].base.is_none()) {
            return Ok(Some(Vec::new()));
        }
        let base = self.base_here(span)?;
        let Some(init) = self.world.method(base, "__init__") else {
            if self.world.infos[large(base.0)].data.is_none() && call.args.is_empty() {
                return Ok(Some(Vec::new()));
            }
            let made = self.made_of_fields(base, (&call, Vec::new()), span)?;
            return self.filled_from(base, made, span).map(Some);
        };
        let boxed = if self.takes_anything(base) {
            let given = self.all(&call.args, Self::expr)?;
            self.made_error(base, given, span)?
        } else {
            self.told_above(init, base, span)?;
            self.invoke(init, Sent { own: None, call: &call, made: Vec::new() }, span)?
        };
        self.filled_from(base, boxed, span).map(Some)
    }

    fn asks_base(&mut self, call: &ast::Call) -> Option<ast::Call> {
        let exprs = self.exprs;
        let ast::ExprKind::Attribute(of, name) = &exprs[call.callee].kind else {
            return None;
        };
        if &**name != "__init__" {
            return None;
        }
        match &exprs[*of].kind {
            ast::ExprKind::Call(inner) if self.is_builtin(inner.callee, "super") => Some(call.clone()),
            ast::ExprKind::Name(home) => {
                let own = self.own_name()?;
                let is_own =
                    |id: &ast::ExprId| matches!(&exprs[*id].kind, ast::ExprKind::Name(n) if *n == own);
                let class = self.class_called(home)?;
                let own = self.scope.own.as_ref().and_then(Type::class)?;
                let is_base = own != class && self.world.classes.is_below(own, class);
                let (_, rest) = call.args.split_first().filter(|(first, _)| is_base && is_own(first))?;
                Some(ast::Call { callee: call.callee, args: rest.to_vec(), keywords: call.keywords.clone() })
            }
            _ => None,
        }
    }

    fn filled_from(&mut self, base: ClassId, boxed: ExprId, span: Span) -> Checked<Vec<types::StmtKind>> {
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
        Ok(out)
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
