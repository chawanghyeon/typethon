use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Name, StmtKind as Ast};
use types::{ClassId, ExprId, ExprKind, FuncId, Type};

use crate::args::Sent;
use crate::context::FnCx;
use crate::names::classes;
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
        let Some(base) = self.library_class(classes::BASE_EXCEPTION) else {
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
    fn line_of(&self, decl: usize) -> Option<ClassId> {
        let own = self.scope.own.as_ref().and_then(Type::class)?;
        let above = self.world.classes.lines_above(own);
        above.into_iter().find(|id| self.world.infos[large(id.0)].decl == decl)
    }

    fn class_here(&self) -> Option<ClassId> {
        self.line_of(self.world.func(self.id).home?)
    }

    fn base_built(&mut self, named: Option<ClassId>, span: Span) -> Checked<Option<ClassId>> {
        let own = self.scope.own.as_ref().and_then(Type::class).ok_or(Failed)?;
        let home = self.class_here().map(|class| self.world.infos[large(class.0)].decl);
        let lineage = self.world.lineage(self.world.infos[large(own.0)].decl);
        let builds = |decl: &usize| {
            let class = &self.world.class_decls[*decl];
            self.world.is_data_class(*decl) || class.method("__init__").is_some()
        };
        let after = lineage.into_iter().skip_while(|decl| Some(*decl) != home).skip(1);
        let mut inits = after.filter(builds);
        let next = inits.next();
        let direct = self.class_here().map(|class| self.world.classes.direct(class)).unwrap_or_default();
        let through = |found: ClassId| {
            let holds = |one: &ClassId| self.world.classes.lines_above(*one).contains(&found);
            direct.into_iter().find(holds).unwrap_or(found)
        };
        let Some(found) = named.or_else(|| self.line_of(next?).map(through)) else {
            return Ok(None);
        };
        let calls_on = |decl: usize| {
            let class = &self.world.class_decls[decl];
            let exprs = &self.world.units[class.unit].module.exprs;
            class
                .method("__init__")
                .is_some_and(|(_, init, _)| init.body.iter().any(|stmt| starts_above(exprs, stmt)))
        };
        let decl = next.unwrap_or(self.world.infos[large(found.0)].decl);
        let beside = |other: usize| !self.world.lineage(decl).contains(&other);
        if named.is_none() && calls_on(decl) && inits.any(beside) {
            return self
                .unsupported("a `super().__init__()` that goes on to the next of several bases", span);
        }
        Ok(Some(found))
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
        let Some(own) = self.scope.own.as_ref().and_then(Type::class) else {
            self.base_here(span)?;
            return Err(Failed);
        };
        if &**name == "__init__" {
            return self.unsupported("`super().__init__()` inside an expression", span);
        }
        let at = match self.next_method(own, name) {
            Some(at) => at,
            None => {
                let base = self.base_here(span)?;
                self.known_method(base, name, span)?
            }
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
        let is_program = home.is_some_and(|home| self.world.class_decls[home].in_program());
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
        let Some((call, named)) = self.asks_base(call) else {
            return Ok(None);
        };
        let base = match self.base_built(named, span)? {
            Some(base) => base,
            None if call.args.is_empty() => return Ok(Some(Vec::new())),
            None => self.base_here(span)?,
        };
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

    fn asks_base(&mut self, call: &ast::Call) -> Option<(ast::Call, Option<ClassId>)> {
        let exprs = self.exprs;
        let ast::ExprKind::Attribute(of, name) = &exprs[call.callee].kind else {
            return None;
        };
        if &**name != "__init__" {
            return None;
        }
        match &exprs[*of].kind {
            ast::ExprKind::Call(inner) if self.is_builtin(inner.callee, "super") => {
                Some((call.clone(), None))
            }
            ast::ExprKind::Name(home) => {
                let own = self.own_name()?;
                let is_own =
                    |id: &ast::ExprId| matches!(&exprs[*id].kind, ast::ExprKind::Name(n) if *n == own);
                let class = self.class_called(home)?;
                let own = self.scope.own.as_ref().and_then(Type::class)?;
                let is_base = own != class && self.world.classes.is_below(own, class);
                let (_, rest) = call.args.split_first().filter(|(first, _)| is_base && is_own(first))?;
                let args = rest.to_vec();
                Some((ast::Call { callee: call.callee, args, keywords: call.keywords.clone() }, Some(class)))
            }
            _ => None,
        }
    }

    fn filled_from(&mut self, base: ClassId, boxed: ExprId, span: Span) -> Checked<Vec<types::StmtKind>> {
        let mut out = Vec::new();
        let mut made = boxed;
        loop {
            made = match self.tree[made].kind.clone() {
                ExprKind::Into(inner) => inner,
                ExprKind::Block(stmts, value) => {
                    out.extend(stmts.into_iter().map(|stmt| stmt.kind));
                    value
                }
                ExprKind::Set(local, value, then) => {
                    out.push(types::StmtKind::Set(local, value));
                    then
                }
                _ => break,
            };
        }
        let own = self.own_name().ok_or(Failed)?;
        let own = self.named(&own, span)?;
        let (local, read) = self.kept(made);
        out.push(types::StmtKind::Set(local, made));
        let class = self.of(own).class().ok_or(Failed)?;
        let names: Vec<Name> = self.world.classes[class].fields.iter().map(|one| one.name.clone()).collect();
        for (at, field) in self.world.classes[base].fields.clone().into_iter().enumerate() {
            let from = self.add(ExprKind::Field(read, at), field.kind.clone(), span);
            if let Some(at) = names.iter().position(|name| *name == field.name) {
                let into = self.add(ExprKind::Field(own, at), field.kind, span);
                out.push(types::StmtKind::Store(into, from));
            }
        }
        Ok(out)
    }
}
