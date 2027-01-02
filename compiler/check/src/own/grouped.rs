use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Name};
use types::{ClassId, ExprId, ExprKind, Handler, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::{classes, functions, methods};

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn leaves_clause<T>(&mut self, what: &str, span: Span) -> Checked<T> {
        let text =
            format!("`{what}` cannot leave an `except*` block, as another clause may still have to run");
        let fix = Fix::help(format!("set a variable there and `{what}` after the `try`"));
        self.fail_with(Code::InvalidExcept, span, text, fix)
    }

    fn no_groups(&mut self, handler: &ast::Handler) -> Checked<()> {
        let Some(class) = handler.class else {
            return self.unsupported("`except*` without a class", handler.span);
        };
        for id in self.each_class(class) {
            if let Ast::Name(name) = &self.exprs[id].kind
                && matches!(&**name, "ExceptionGroup" | "BaseExceptionGroup")
            {
                let text = format!(
                    "`except*` catches the exceptions inside a group, so it cannot name `{name}` itself"
                );
                let fix =
                    Fix::help(format!("write `except {name}`, or name the classes of the exceptions inside"));
                return self.fail_with(Code::InvalidExcept, self.exprs[id].span, text, fix);
            }
        }
        Ok(())
    }

    fn error_held(&mut self, class: ClassId, span: Span) -> (LocalId, ExprId) {
        let of = self.world.type_of(class);
        let local = self.local(&Name::from(""), of, span);
        (local, self.local_read(local, span))
    }

    pub(crate) fn grouped(&mut self, handlers: &'a [ast::Handler], span: Span) -> Checked<Handler> {
        let decl = self.world.library_class(classes::EXCEPTION).ok_or(Failed)?;
        let class = self.world.class(decl, Vec::new());
        let (caught, error) = self.error_held(class, span);
        let decl = self.world.library_class(classes::CLAUSES).ok_or(Failed)?;
        let made = self.made_object(decl, vec![error], span)?;
        let (clauses, read) = self.kept(made);
        let mut out = vec![StmtKind::Set(clauses, made)];
        let before = self.narrowed.clone();
        let mut ways = vec![(true, before.clone())];
        for (at, handler) in handlers.iter().enumerate() {
            self.reached = true;
            self.narrowed.clone_from(&before);
            let is_last = at + 1 == handlers.len();
            out.extend(self.clause(handler, read, (class, is_last, at == 0))?);
            ways.push((self.reached, self.narrowed.clone()));
        }
        self.meet(ways);
        let left = self.part_of(read, methods::LEFT, Vec::new(), span)?;
        let (kept, left_read) = self.kept(left);
        out.push(StmtKind::Set(kept, left));
        let is_none = self.is_member(left_read, vec![Type::None], span);
        let some = self.of(left_read).without(|one| *one == Type::None);
        let again = self.seen_as(left_read, some);
        let raise = Stmt { kind: StmtKind::Raise(again), span };
        out.push(StmtKind::If(is_none, Vec::new(), vec![raise]));
        out.extend([kept, clauses].map(StmtKind::Delete));
        let body = out.into_iter().map(|kind| Stmt { kind, span }).collect();
        Ok(Handler { classes: vec![class], caught, body })
    }

    fn clause(
        &mut self,
        handler: &'a ast::Handler,
        clauses: ExprId,
        (any, is_last, is_first): (ClassId, bool, bool),
    ) -> Checked<Vec<StmtKind>> {
        let span = handler.span;
        self.no_groups(handler)?;
        let classes = self.classes_caught(handler)?;
        let mut out = self.clause_tests(clauses, &classes, span)?;
        let current = self.part_of(clauses, methods::CURRENT, Vec::new(), span)?;
        let of = self.of(current);
        let part = self.caught_as(handler, of);
        let loops = std::mem::replace(&mut self.loops, 0);
        let clause = self.clause.replace((clauses, part));
        let body = self.handles(handler, part);
        (self.loops, self.clause) = (loops, clause);
        let body = body?;
        let (new, error) = self.error_held(any, span);
        let mut keeps = vec![StmtKind::Expr(self.part_of(clauses, methods::KEEPS, vec![error], span)?)];
        let mut other = Vec::new();
        if is_last {
            keeps.push(self.raises_left(clauses, span)?);
        }
        if is_last && is_first {
            other.push(Stmt { kind: self.raises_left(clauses, span)?, span });
        }
        let keeps = keeps.into_iter().map(|kind| Stmt { kind, span }).collect();
        let again = Handler { classes: vec![any], caught: new, body: keeps };
        let tried = StmtKind::Try(body, vec![again], Vec::new());
        let runs = [StmtKind::Set(part, current), tried, StmtKind::Delete(part)];
        let runs = runs.into_iter().map(|kind| Stmt { kind, span }).collect();
        let takes = self.part_of(clauses, methods::TAKES, Vec::new(), span)?;
        out.push(StmtKind::If(takes, runs, other));
        Ok(out)
    }

    fn raises_left(&mut self, clauses: ExprId, span: Span) -> Checked<StmtKind> {
        self.part_of(clauses, methods::SURELY_LEFT, Vec::new(), span).map(StmtKind::Raise)
    }

    pub(crate) fn split_sent(
        &mut self,
        group: ExprId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let is_group =
            self.method_of(group, methods::DERIVE).is_some() && matches!(&**name, "split" | "subgroup");
        let ([only], true) = (call.args.as_slice(), is_group) else {
            return Ok(None);
        };
        if matches!(self.exprs[*only].kind, Ast::Lambda(..)) {
            let text = "a group is split here by an exception class or a tuple of them, not by a function";
            let fix = Fix::help("test each one in a loop over `group.exceptions`");
            self.world.error_with(Code::InvalidArgumentType, self.exprs[*only].span, text, fix);
            return Err(Failed);
        }
        let mut classes = Vec::new();
        for id in self.each_class(*only) {
            let of = self.of(group);
            classes.extend(self.classes_tested(id, &of)?.iter().filter_map(Type::class));
        }
        let decl = self.world.library_class(classes::CLAUSES).ok_or(Failed)?;
        let made = self.made_object(decl, vec![group], span)?;
        let (clauses, read) = self.kept(made);
        let mut out = vec![StmtKind::Set(clauses, made)];
        out.extend(self.clause_tests(read, &classes, span)?);
        let mut both = self.part_of(read, methods::WHOLE, Vec::new(), span)?;
        if &**name == "subgroup" {
            let all = self.world.sides_of(&self.of(both)).ok_or(Failed)?;
            both = self.add(ExprKind::Field(both, 0), all[0].clone(), span);
        }
        Ok(Some(self.blocked(out, both, span)))
    }

    fn clause_tests(&mut self, clauses: ExprId, classes: &[ClassId], span: Span) -> Checked<Vec<StmtKind>> {
        let count = self.part_of(clauses, methods::STARTS, Vec::new(), span)?;
        let (most, most_read) = self.kept(count);
        let (at, start) = self.counter_from(0, span);
        let at_read = self.local_read(at, span);
        let node = self.part_of(clauses, methods::NODE, vec![at_read], span)?;
        let (local, node_read) = self.kept(node);
        let mut hit = self.truth_of(false, span);
        for class in classes {
            let is = self.add(ExprKind::IsClass(node_read, *class), Type::Bool, span);
            hit = self.add(ExprKind::Or(hit, is), Type::Bool, span);
        }
        let tells = self.part_of(clauses, methods::TELLS, vec![hit], span)?;
        let one = self.literal_int(1, span);
        let next = self.library(functions::RAW_WRAP_ADD, vec![at_read, one], span)?;
        let body = [StmtKind::Set(local, node), StmtKind::Expr(tells), StmtKind::Set(at, next)];
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        let test = self.add(ExprKind::Compare(Compare::Less, at_read, most_read), Type::Bool, span);
        Ok(vec![StmtKind::Set(most, count), start, StmtKind::While(test, body, Vec::new())])
    }

    pub(crate) fn raised_again(&mut self, caught: LocalId, span: Span) -> Checked<Vec<StmtKind>> {
        let mut out = Vec::new();
        if let Some((clauses, _)) = self.clause.filter(|(_, part)| *part == caught) {
            out.push(StmtKind::Expr(self.part_of(clauses, methods::RAISES_AGAIN, Vec::new(), span)?));
        }
        out.push(StmtKind::RaiseAgain(caught));
        Ok(out)
    }
}
