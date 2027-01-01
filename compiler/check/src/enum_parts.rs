use types::syntax::diagnostics::{Code, Span, large, small};
use types::syntax::{self as ast, Compare, ExprKind as Ast, StmtKind as Written};
use types::{ClassId, ExprId, ExprKind, StmtKind, Type};

use crate::bases::Decl;
use crate::context::FnCx;
use crate::derive::answered;
use crate::funcs::Derive;
use crate::names::functions;
use crate::world::World;
use crate::{Checked, Failed};

fn stored(exprs: &ast::Exprs, stmt: &ast::Stmt) -> Option<(ast::Name, ast::ExprId)> {
    let (target, value) = match &stmt.kind {
        Written::Assign(targets, value) => (*targets.first()?, *value),
        Written::Annotated { target, value: Some(value), .. } => (*target, *value),
        _ => return None,
    };
    match &exprs[target].kind {
        Ast::Attribute(_, name) => Some((name.clone(), value)),
        _ => None,
    }
}

impl<'a> FnCx<'_, 'a> {
    fn init_of(&self, class: ClassId) -> Option<(usize, &'a ast::Class, &'a ast::Function)> {
        let decl = &self.world.class_decls[self.world.infos[large(class.0)].decl];
        decl.method("__init__").map(|(_, init, _)| (decl.unit, decl.decl, init))
    }

    pub(crate) fn member_part(&mut self, made: ExprId, name: &str, span: Span) -> Checked<Option<ExprId>> {
        let of = self.of(made);
        let class = of.class().filter(|class| self.world.members_of(*class).is_some());
        let Some((class, (unit, _, init))) = class.and_then(|class| Some((class, self.init_of(class)?)))
        else {
            return Ok(None);
        };
        let exprs = &self.world.units[unit].module.exprs;
        let mut parts = init.body.iter().map(|stmt| stored(exprs, stmt));
        let Some(at) = parts.position(|part| part.is_some_and(|(part, _)| *part == *name)) else {
            return Ok(None);
        };
        let (_, kept) = self.member_kept((class, at), None, span)?;
        let gives = self.of(kept);
        let func = self.world.derived_as(Derive::Part(small(at)), &of, (None, gives.clone()));
        Ok(Some(self.add(ExprKind::Call(func, vec![made]), gives, span)))
    }

    fn member_kept(
        &mut self,
        (class, at): (ClassId, usize),
        given: Option<ast::ExprId>,
        span: Span,
    ) -> Checked<(Vec<StmtKind>, ExprId)> {
        let (unit, _, init) = self.init_of(class).ok_or(Failed)?;
        let outer = (self.scope.unit, self.exprs);
        let (names, kept) = (std::mem::take(&mut self.names), std::mem::take(&mut self.stored));
        (self.scope.unit, self.exprs) = (unit, &self.world.units[unit].module.exprs);
        let made = self.part_worked_out((init, at), given, span);
        (self.scope.unit, self.exprs) = outer;
        (self.names, self.stored) = (names, kept);
        made
    }

    fn part_worked_out(
        &mut self,
        (init, at): (&'a ast::Function, usize),
        given: Option<ast::ExprId>,
        span: Span,
    ) -> Checked<(Vec<StmtKind>, ExprId)> {
        let mut out = Vec::new();
        let args = given.map(|given| match &self.exprs[given].kind {
            Ast::Tuple(all) => all.clone(),
            _ => vec![given],
        });
        let mut kinds = Vec::new();
        for param in init.params.iter().skip(1) {
            let annotation = param.annotation.ok_or(Failed)?;
            kinds.push(crate::kinds::annotated(self.world, &self.scope.clone(), annotation)?);
        }
        for (place, (param, kind)) in init.params.iter().skip(1).zip(kinds).enumerate() {
            let local = self.local(&param.name, kind.clone(), span);
            if let Some(args) = &args {
                let arg = args.get(place).copied().or(param.default).ok_or(Failed)?;
                let made = self.expected(arg, Some(&kind))?;
                out.push(StmtKind::Set(local, made));
            }
            self.names.insert(param.name.clone(), local);
        }
        let (_, value) = init.body.get(at).and_then(|stmt| stored(self.exprs, stmt)).ok_or(Failed)?;
        Ok((out, self.expr(value)?))
    }

    pub(crate) fn part_body(&mut self, at: u32, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let class = of.class().ok_or(Failed)?;
        let members = self.world.members_of(class).ok_or(Failed)?;
        let (unit, decl, _) = self.init_of(class).ok_or(Failed)?;
        let exprs = &self.world.units[unit].module.exprs;
        let given = self.given(0, span);
        let mut out = Vec::new();
        for (name, value, _) in decl.assigned(exprs) {
            let Some(number) = members.place(name) else { continue };
            let number = self.literal_int(i64::from(small(number)), span);
            let place = self.add(ExprKind::Field(given, 0), Type::Int, span);
            let test = self.add(ExprKind::Compare(Compare::Eq, place, number), Type::Bool, span);
            let (before, made) = self.member_kept((class, large(at)), Some(value), span)?;
            let made = self.blocked(before, made, span);
            out.push(answered(test, made, span));
        }
        let text = self.text_literal("member", span);
        out.push(StmtKind::Expr(self.library(functions::FAIL_INDEX, vec![text], span)?));
        Ok(out)
    }
}

impl World<'_> {
    pub(crate) fn told_filled(&mut self, of: &Decl, init: &ast::Function, span: Span) {
        let is_plain =
            |param: &ast::Param| matches!(param.passing, ast::Passing::Position | ast::Passing::Either);
        if init.params.is_empty() || !init.params.iter().all(is_plain) {
            let text = "the `__init__` of an enum takes `self` and plain parameters";
            return self.error(Code::InvalidClassDefinition, span, text);
        }
        for stmt in &init.body {
            let part = stored(of.exprs, stmt).filter(|(_, value)| {
                matches!(&of.exprs[*value].kind, Ast::Name(name)
                    if init.params.iter().skip(1).any(|param| param.name == *name))
            });
            let text = match part {
                None => "the `__init__` of an enum holds `self.field = parameter`".to_owned(),
                Some((name, _))
                    if &*name != "_value_"
                        && (name.starts_with('_') || matches!(&*name, "name" | "value")) =>
                {
                    format!("`{name}` is not a field name an enum can use")
                }
                Some(_) => continue,
            };
            return self.error(Code::InvalidClassDefinition, stmt.span, text);
        }
        self.told_counts(of, init);
    }

    fn told_counts(&mut self, of: &Decl, init: &ast::Function) {
        let most = init.params.len() - 1;
        let least = init.params.iter().skip(1).filter(|param| param.default.is_none()).count();
        for (_, value, _) in of.decl.assigned(of.exprs) {
            let given = match &of.exprs[value].kind {
                Ast::Tuple(all) => all.len(),
                _ => 1,
            };
            let how = match (given > most, given < least) {
                (true, _) => "more",
                (_, true) => "fewer",
                _ => continue,
            };
            let text = format!("the member has {how} values than `__init__` takes");
            return self.error(Code::InvalidClassDefinition, of.exprs[value].span, text);
        }
    }
}
