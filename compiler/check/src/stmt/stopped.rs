use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, ExprId, ExprKind, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::{classes, methods};
use declare::read::flow::each_expr;

impl FnCx<'_, '_> {
    pub(crate) fn stop_read(&self, of: ast::ExprId, name: &str) -> Option<Name> {
        let held = self.exprs[of].name().filter(|_| name == "value")?;
        Some(value_of(held)).filter(|held| self.names.contains_key(held))
    }

    pub(super) fn with_stop(
        &mut self,
        (tried, handler): (&[ast::Stmt], &ast::Handler),
        classes: &[ClassId],
        handles: impl FnOnce(&mut Self) -> Checked<Vec<Stmt>>,
    ) -> Checked<Vec<Stmt>> {
        let is_stop = |class: &ClassId| {
            Some(self.world.infos[large(class.0)].decl) == self.world.library_class(classes::STOP_ITERATION)
        };
        let Some(name) = handler.name.as_ref().filter(|_| matches!(classes, [one] if is_stop(one))) else {
            return handles(self);
        };
        let Some(at) = self.reads_stop(&handler.body, name) else {
            return handles(self);
        };
        let held = self.one_stepped(tried, at)?;
        let value = self.ended_with(held, at)?;
        let local = self.hidden(self.of(value), at);
        self.names.insert(value_of(name), local);
        let body = handles(self);
        self.names.remove(&value_of(name));
        let first = Stmt { kind: StmtKind::Set(local, value), span: at };
        Ok(std::iter::once(first).chain(body?).collect())
    }

    fn reads_stop(&self, body: &[ast::Stmt], name: &Name) -> Option<Span> {
        let mut found = None;
        each_expr(self.exprs, body, &mut |id| {
            if let Ast::Attribute(of, field) = &self.exprs[id].kind
                && &**field == "value"
                && self.exprs[*of].name() == Some(name)
            {
                found.get_or_insert(self.exprs[id].span);
            }
        });
        found
    }

    fn one_stepped(&mut self, tried: &[ast::Stmt], at: Span) -> Checked<ExprId> {
        let (mut other, mut stepped) = (None, Vec::new());
        each_expr(self.exprs, tried, &mut |id| {
            let Ast::Call(call) = &self.exprs[id].kind else { return };
            if self.may_stop(call.callee) {
                other = Some(self.exprs[id].span);
            }
            if self.is_builtin(call.callee, "next") && call.args.len() == 1 {
                stepped.push(call.args[0]);
            }
        });
        let shown = self.world.input.sources.text(at).to_owned();
        if let Some(other) = other {
            let other = self.world.input.sources.text(other);
            let text = format!("`{shown}` may come from `{other}`, which this `try` also runs");
            let fix = Fix::help("move it out of the `try`, and leave `next(it)` there");
            return self.fail_with(Code::InvalidGenerator, at, text, fix);
        }
        let names: Option<std::collections::BTreeSet<&Name>> =
            stepped.iter().map(|id| self.exprs[*id].name()).collect();
        if let (Some(1), [first, ..]) = (names.map(|names| names.len()), stepped.as_slice()) {
            return self.iterating(*first);
        }
        let text =
            format!("`{shown}` is what one generator returned, and this `try` does not tell which one");
        let fix = Fix::help("call `next(it)` in the `try`, with one variable that holds the generator");
        self.fail_with(Code::InvalidGenerator, at, text, fix)
    }

    fn may_stop(&self, callee: ast::ExprId) -> bool {
        let yields = |decl: &ast::Function| {
            let mut found = false;
            each_expr(self.exprs, &decl.body, &mut |id| {
                found |= matches!(self.exprs[id].kind, Ast::Yield(_) | Ast::YieldFrom(_));
            });
            found
        };
        let unit = &self.world.units[self.scope.unit].found;
        match &self.exprs[callee].kind {
            Ast::Name(name) => {
                self.is_variable(name)
                    || unit.functions.iter().any(|(decl, _)| decl.name == *name && !yields(decl))
            }
            Ast::Attribute(_, name) => {
                let own = self.world.class_decls.iter().filter(|class| class.unit == self.scope.unit);
                own.filter_map(|class| class.method(name)).any(|(_, decl, _)| !yields(decl))
            }
            _ => false,
        }
    }

    fn ended_with(&mut self, held: ExprId, at: Span) -> Checked<ExprId> {
        let of = self.of(held);
        let result = self.world.iterated(&of).map(|(_, result)| result);
        if result.is_none_or(|result| matches!(result, Type::None | Type::Never)) {
            let (stop, it) =
                (self.world.input.sources.text(at), self.world.input.sources.text(self.tree[held].span));
            let text = format!("`{stop}` has no value, as `{it}` is `{of}`");
            let fix =
                Fix::help("annotate the generator `Generator[T, None, R]` and end it with `return value`");
            return self.fail_with(Code::InvalidGenerator, at, text, fix);
        }
        self.answer_if_any(held, at)
    }

    pub(super) fn forgets_answer(&mut self, held: ExprId, span: Span) -> Checked<Vec<StmtKind>> {
        let result = self.world.iterated(&self.of(held)).map(|(_, result)| result);
        if result.is_none_or(|result| matches!(result, Type::None | Type::Never)) {
            return Ok(Vec::new());
        }
        let forget = self.method_of(held, methods::FORGET).ok_or(Failed)?;
        Ok(vec![StmtKind::Expr(self.send(forget, held, Vec::new(), span)?)])
    }

    pub(super) fn own_answer(&mut self, held: ExprId, span: Span) -> Checked<ExprId> {
        let answer = self.method_of(held, methods::ANSWER).ok_or(Failed)?;
        self.send(answer, held, Vec::new(), span)
    }

    pub(super) fn answer_if_any(&mut self, held: ExprId, span: Span) -> Checked<ExprId> {
        let has = self.method_of(held, methods::HAS_ANSWER).ok_or(Failed)?;
        let test = self.send(has, held, Vec::new(), span)?;
        let value = self.own_answer(held, span)?;
        let joined = Type::union([self.of(value), Type::None]);
        let none = self.literal(&ast::Literal::None, span)?;
        let [value, none] = [value, none].map(|side| self.fitted(side, &joined));
        let (value, none) = (value.ok_or(Failed)?, none.ok_or(Failed)?);
        Ok(self.add(ExprKind::Choice(test, value, none), joined, span))
    }
}

fn value_of(name: &Name) -> Name {
    Name::from(format!("{name}.value").as_str())
}
