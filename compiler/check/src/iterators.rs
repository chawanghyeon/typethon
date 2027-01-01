use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, StmtKind as AstStmt};
use types::{ExprId, ExprKind, FuncId, Handler, Hold, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::flow::each_stmt;
use crate::given::{given_by, stored};
use crate::narrow::Start;
use crate::sources::{Gives, Source};
use crate::world::World;
use crate::{Checked, Failed};

const NEXT: &str = "__next__";
const NEXT_WAIT: &str = "__anext__";

impl World<'_> {
    pub(crate) fn gives_itself(&self, id: FuncId) -> bool {
        let func = self.func(id);
        let exprs = &self.units[func.scope.unit].module.exprs;
        let own = func.decl.and_then(|decl| decl.params.first()).map(|param| &param.name);
        let is_own = |id: ast::ExprId| matches!(&exprs[id].kind, Ast::Name(name) if Some(name) == own);
        let returns = matches!(func.body.last().map(|stmt| &stmt.kind),
            Some(AstStmt::Return(Some(value))) if is_own(*value));
        if let "__enter__" | "__aenter__" = &*func.name {
            return returns;
        }
        let next = match &*func.name {
            "__iter__" => NEXT,
            "__aiter__" => NEXT_WAIT,
            _ => return false,
        };
        returns
            && func.home.is_some_and(|home| {
                let lineage = self.lineage(home);
                lineage.into_iter().any(|decl| self.class_decls[decl].method(next).is_some())
            })
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn item_of_tuples(&mut self, all: &[Type], span: Span) -> Option<Type> {
        let mut item = None;
        for one in all {
            let Type::Tuple(parts) = one else {
                return None;
            };
            for part in parts.iter() {
                item = Some(match item {
                    Some(known) => self.one_type(&known, part, span).ok()?,
                    None => part.clone(),
                });
            }
        }
        item
    }

    pub(crate) fn own_iterator(&mut self, made: ExprId, span: Span) -> Checked<Option<Source>> {
        let Some(func) = self.method_of(made, "__iter__") else {
            return Ok(None);
        };
        if !self.world.gives_itself(func) {
            let made = self.send(func, made, Vec::new(), span)?;
            let is_iterator = self.world.classes.is_iterator(&self.of(made));
            return if is_iterator { self.iterator_source(made, span).map(Some) } else { Ok(None) };
        }
        let mut before = Vec::new();
        let read = if self.may_change_hands(made, span) {
            let (local, kept) = self.lent(made);
            before.push(self.starts(local, made));
            kept
        } else {
            self.held_first(made, &mut before)
        };
        before.push(StmtKind::Expr(self.send(func, read, Vec::new(), span)?));
        let mut source = self.asked_each(read, span, false)?;
        before.append(&mut source.before);
        source.before = before;
        Ok(Some(source))
    }

    fn may_change_hands(&self, made: ExprId, span: Span) -> bool {
        let Some(spot) = self.spot(made) else {
            return false;
        };
        let Start::Local(local) = spot.start else {
            return true;
        };
        let name = &self.locals[large(local.0)].name;
        let mut is_given = !spot.fields.is_empty();
        each_stmt(self.body, &mut |stmt| match &stmt.kind {
            AstStmt::For { items, inside, .. } if self.exprs[*items].span == span => {
                is_given |= stored(self.exprs, &inside.body).contains(name);
            }
            _ => {}
        });
        is_given
    }

    pub(crate) fn asked_each(&mut self, made: ExprId, span: Span, is_async: bool) -> Checked<Source> {
        let (next, ended) =
            if is_async { (NEXT_WAIT, "StopAsyncIteration") } else { (NEXT, "StopIteration") };
        let mut before = Vec::new();
        let mut read = made;
        if self.spot(made).is_none() && !matches!(self.tree[made].kind, ExprKind::Local(_)) {
            let (local, kept) = self.kept(made);
            before.push(StmtKind::Set(local, made));
            read = kept;
        }
        let next = self.method_of(read, next).ok_or(Failed)?;
        let given = self.send_wait(next, (read, Vec::new()), span, is_async)?;
        let (test, item) = self.until_raised(given, ended, span)?;
        Ok(Source::new(before, test, Gives::One(item)))
    }

    fn ends_first(&self, item: LocalId) -> Option<StmtKind> {
        let held = &self.locals[large(item.0)];
        let is_own = held.hold == Hold::Own && !self.world.classes.is_shared(&held.kind);
        is_own.then_some(StmtKind::Delete(item))
    }

    pub(crate) fn until_raised(
        &mut self,
        given: ExprId,
        ended: &str,
        span: Span,
    ) -> Checked<(ExprId, ExprId)> {
        let (item, item_read) = self.kept(given);
        let ((more, more_read), no, yes) = self.flag(span);
        let ended = self.world.library_class(ended).ok_or(Failed)?;
        let class = self.world.class(ended, Vec::new());
        let caught = self.hidden(self.world.type_of(class), span);
        let one = |kind| vec![Stmt { kind, span }];
        let handler = Handler { classes: vec![class], caught, body: one(StmtKind::Set(more, no)) };
        let tried = StmtKind::Try(one(StmtKind::Set(item, given)), vec![handler], Vec::new());
        let steps = self.ends_first(item).into_iter().chain([StmtKind::Set(more, yes), tried]).collect();
        let test = self.blocked(steps, more_read, span);
        Ok((test, item_read))
    }

    pub(crate) fn unsifted(&mut self, items: ast::ExprId) -> Checked<Source> {
        let span = self.exprs[items].span;
        let mut source = self.source(items)?;
        let Some((mut binds, test)) = source.keeps.take() else {
            return Ok(source);
        };
        let gives = source.taken();
        let item = self.joined_up(gives, span);
        let (local, read) = self.item_held(item);
        let is_every = matches!(self.tree[test].kind, ExprKind::Literal(Literal::Bool(true)));
        let starts = self.starts(local, item);
        source.test = if is_every {
            binds.extend(self.ends_first(local));
            binds.push(starts);
            let then = self.blocked(binds, test, span);
            self.add(ExprKind::And(source.test, then), Type::Bool, span)
        } else {
            let ((found, is_found), no, yes) = self.flag(span);
            let all = |kinds: Vec<StmtKind>| kinds.into_iter().map(|kind| Stmt { kind, span }).collect();
            let keeps = all(vec![starts, StmtKind::Set(found, yes), StmtKind::Break]);
            binds.push(StmtKind::If(test, keeps, Vec::new()));
            let seeks = StmtKind::While(source.test, all(binds), Vec::new());
            let steps = self.ends_first(local).into_iter().chain([StmtKind::Set(found, no), seeks]).collect();
            self.blocked(steps, is_found, span)
        };
        source.gives = Gives::One(read);
        Ok(source)
    }

    pub(crate) fn item_held(&mut self, item: ExprId) -> (LocalId, ExprId) {
        if self.is_lent_place(item) { self.lent(item) } else { self.kept(item) }
    }

    pub(crate) fn expressed(&mut self, made: ast::ExprId, over: &[ast::Over], span: Span) -> Checked<Source> {
        let [one] = over else {
            return self.unsupported("a generator expression of two loops here", span);
        };
        let changed =
            given_by(self.exprs, &[made].into_iter().chain(one.tests.iter().copied()).collect::<Vec<_>>());
        self.forget(&changed);
        let (names, narrowed) = (self.names.clone(), self.narrowed.clone());
        let source = self.expressed_in(made, one, span);
        self.names = names;
        self.back_to(narrowed);
        source
    }

    fn expressed_in(&mut self, made: ast::ExprId, one: &ast::Over, span: Span) -> Checked<Source> {
        let (mut source, binds) = self.entered(one)?;
        if source.keeps.is_some() {
            return self.unsupported("a `filter` inside a generator expression", span);
        }
        let mut all: Option<ExprId> = None;
        for test in &one.tests {
            let (test, (yes, _)) = self.tested(*test)?;
            self.narrow(&yes);
            all = Some(match all {
                Some(first) => self.add(ExprKind::And(first, test), Type::Bool, span),
                None => test,
            });
        }
        let test = match all {
            Some(test) => test,
            None => self.add(ExprKind::Literal(Literal::Bool(true)), Type::Bool, span),
        };
        source.keeps = Some((binds, test));
        source.iterator = None;
        source.gives = Gives::One(self.expr(made)?);
        Ok(source)
    }

    fn answer_of(&mut self, func: ast::ExprId, span: Span) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Ast::Lambda(of) = &exprs[func].kind
            && let ([], [ast::Stmt { kind: AstStmt::Return(Some(value)), .. }]) =
                (&of.params[..], &of.body[..])
        {
            return self.expr(*value);
        }
        self.call(&ast::Call { callee: func, args: Vec::new(), keywords: Vec::new() }, None, span)
    }

    pub(crate) fn asked_until(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let [func, last] = call.args[..] else {
            return self.miscounted("iter", call.args.len(), span);
        };
        let last = self.expr(last)?;
        let (kept, last_read) = self.kept(last);
        let made = self.answer_of(func, span)?;
        let (more, read) = self.until_raised(made, "StopIteration", span)?;
        let test = self.compared(Compare::NotEq, read, last_read, span)?;
        let test = self.add(ExprKind::And(more, test), Type::Bool, span);
        let some = self.of(read).without(|one| *one == Type::None);
        let read = if self.of(last) == Type::None { self.seen_as(read, some) } else { read };
        Ok(Source::new(vec![StmtKind::Set(kept, last)], test, Gives::One(read)))
    }
}
