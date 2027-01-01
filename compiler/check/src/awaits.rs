use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Literal, Name};
use types::{ExprId, ExprKind, FuncId, Mode, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::flow::each_expr;
use crate::flow::given_again;
use crate::funcs::{Derive, has};
use crate::nested::LAMBDA;
use crate::sources::{Gives, Source};
use crate::world::World;
use crate::{Checked, Failed};

const AWAIT: &str = "__await__";
const WAITS: &str = "__waits__";
pub(crate) const WRAP: &str = "__wrap__";

impl World<'_> {
    pub(crate) fn waits(&self, of: &Type) -> bool {
        matches!(self.iterated(of), Some((Type::None, _)))
    }

    pub(crate) fn waited_items(&self, of: &Type) -> Option<Type> {
        let class = of.class().filter(|_| self.classes.is_iterator(of))?;
        match self.infos[large(class.0)].args.as_slice() {
            [gives] => Some(gives.clone()),
            _ => None,
        }
    }

    pub(crate) fn async_iterator(&mut self, gives: Type) -> Checked<Type> {
        let decl = self.library_class("AsyncGenerator").ok_or(Failed)?;
        Ok(self.class_type(decl, vec![gives]))
    }

    pub(crate) fn has_yield(&self, id: FuncId) -> bool {
        let func = self.func(id);
        let exprs = &self.units[func.scope.unit].module.exprs;
        let mut found = false;
        each_expr(exprs, func.body, &mut |id| {
            found |= matches!(exprs[id].kind, ast::ExprKind::Yield(_) | ast::ExprKind::YieldFrom(_));
        });
        found
    }

    pub(crate) fn wrapper(&self, unit: usize, annotation: ast::ExprId) -> Option<usize> {
        let exprs = &self.units[unit].module.exprs;
        let of = match &exprs[annotation].kind {
            ast::ExprKind::Subscript(of, _) => *of,
            _ => return None,
        };
        let decl = self.class_decl(unit, of).filter(|_| unit > 0)?;
        self.class_decls[decl].method(WRAP).is_some().then_some(decl)
    }
}

impl FnCx<'_, '_> {
    fn is_async(&self) -> bool {
        self.world.func(self.id).is_async()
    }

    pub(crate) fn awaited(&mut self, of: ast::ExprId, span: Span) -> Checked<ExprId> {
        if !self.is_async() {
            return self.fail(Code::InvalidAsync, span, "`await` is used outside an `async def`");
        }
        let made = self.iterating(of)?;
        self.only_waits = false;
        let kind = self.of(made);
        if self.method_of(made, AWAIT).is_none() && !self.world.waits(&kind) && !kind.is_unknown() {
            let text = format!("cannot await {kind}");
            return self.fail(Code::InvalidAsync, self.exprs[of].span, text);
        }
        self.awaited_made(made, span)
    }

    pub(crate) fn awaited_only(&mut self, of: ast::ExprId, span: Span) -> Checked<ExprId> {
        if !self.is_async() {
            return self.awaited(of, span);
        }
        self.only_waits = matches!(self.exprs[of].kind, ast::ExprKind::Call(_));
        self.unpacks = self.only_waits;
        let made = self.iterating(of)?;
        (self.only_waits, self.unpacks) = (false, false);
        let made = match self.method_of(made, "__wait__") {
            Some(waits) => self.send(waits, made, Vec::new(), span)?,
            None => made,
        };
        self.awaited_made(made, span)
    }

    pub(crate) fn awaited_made(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let kind = self.of(made);
        if let (Some(waits), Some(woken)) = (self.method_of(made, WAITS), self.method_of(made, "__woken__")) {
            return self.paused(made, (waits, woken), span);
        }
        let made = match self.method_of(made, AWAIT) {
            _ if self.world.waits(&kind) => made,
            Some(waits) => self.send(waits, made, Vec::new(), span)?,
            None => return self.fail(Code::InvalidAsync, span, format!("cannot await {kind}")),
        };
        let source = self.iterator_source(made, span)?;
        self.passed_on(source, None, span)
    }

    fn paused(&mut self, made: ExprId, (waits, woken): (FuncId, FuncId), span: Span) -> Checked<ExprId> {
        let (local, read) = self.kept(made);
        let asks = self.send(waits, read, Vec::new(), span)?;
        let none = self.literal(&Literal::None, span)?;
        let gives = if self.asks_wait() { StmtKind::Yield(None, None) } else { self.gives(none, span)? };
        self.may_change();
        let waits = StmtKind::If(asks, vec![Stmt { kind: gives, span }], Vec::new());
        let value = self.send(woken, read, Vec::new(), span)?;
        Ok(self.blocked(vec![StmtKind::Set(local, made), waits], value, span))
    }

    pub(crate) fn asks_wait(&self) -> bool {
        self.yields
            .as_ref()
            .and_then(|yields| yields.gives.as_ref())
            .is_some_and(|gives| *gives != Type::None)
            && self.is_async()
    }

    pub(crate) fn send_wait(
        &mut self,
        func: FuncId,
        (own, args): (ExprId, Vec<ExprId>),
        span: Span,
        is_async: bool,
    ) -> Checked<ExprId> {
        let made = self.send(func, own, args, span)?;
        if is_async { self.awaited_made(made, span) } else { Ok(made) }
    }

    pub(crate) fn waited_step(&mut self, first: ExprId, read: ExprId, span: Span) -> Checked<ExprId> {
        self.may_change();
        let (more, more_read) = self.kept(first);
        let has = self.method_of(read, "has_given").ok_or(Failed)?;
        let has = self.send(has, read, Vec::new(), span)?;
        let waits = self.not(has, span);
        let test = self.add(ExprKind::And(more_read, waits), Type::Bool, span);
        let step = self.method_of(read, "step").ok_or(Failed)?;
        let again = self.send(step, read, Vec::new(), span)?;
        let body = [StmtKind::Yield(None, None), StmtKind::Set(more, again)];
        let body = body.map(|kind| Stmt { kind, span }).to_vec();
        Ok(self.blocked(
            vec![StmtKind::Set(more, first), StmtKind::While(test, body, Vec::new())],
            more_read,
            span,
        ))
    }

    pub(crate) fn keeps_source(&mut self, items: ast::ExprId, body: &[ast::Stmt]) -> Checked<()> {
        let ast::ExprKind::Name(name) = &self.exprs[items].kind else {
            return Ok(());
        };
        let Some(span) = given_again(self.exprs, body, name) else {
            return Ok(());
        };
        let text =
            format!("`{name}` is read again on each turn of this `async for`, so it is not assigned inside");
        let help = Fix::help("assign the new iterator to another name");
        self.fail_with(Code::InvalidAssignment, span, text, help)
    }

    pub(crate) fn waited_source(&mut self, items: ast::ExprId) -> Checked<Source> {
        let span = self.exprs[items].span;
        let made = self.iterating(items)?;
        let (mut before, mut after, mut read) = (Vec::new(), Vec::new(), made);
        if let Some(begins) = self.method_of(made, "__aiter__") {
            read = self.held_first(made, &mut before);
            let begun = self.send(begins, read, Vec::new(), span)?;
            if self.world.gives_itself(begins) {
                before.push(StmtKind::Expr(begun));
                let mut source = self.asked_each(read, span, true)?;
                before.append(&mut source.before);
                source.before = before;
                return Ok(source);
            }
            read = begun;
        }
        if self.world.waited_items(&self.of(read)).is_none() {
            let text = format!("`async for` cannot loop over {}", self.of(made));
            return self.fail(Code::InvalidLoop, span, text);
        }
        let read = self.stepper(read, &mut before, &mut after);
        let (first, value) = self.step_and_item(read, span)?;
        let test = self.waited_step(first, read, span)?;
        let mut source = Source::new(before, test, Gives::One(value));
        source.after = after;
        Ok(source)
    }

    pub(crate) fn wrapped_wait(&mut self, decl: usize, made: ExprId) -> Checked<ExprId> {
        self.wrapped_by((decl, WRAP), &self.of(made), made)
    }

    pub(crate) fn wrapped_by(
        &mut self,
        (decl, by): (usize, &str),
        frame: &Type,
        made: ExprId,
    ) -> Checked<ExprId> {
        let Some((Type::None, result)) = self.world.iterated(frame) else {
            return Ok(made);
        };
        let class = self.world.class(decl, vec![result]);
        let func = self.world.method(class, by).ok_or(Failed)?;
        let span = self.tree[made].span;
        let result = self.result_of(func, span)?;
        Ok(self.add(ExprKind::Call(func, vec![made]), result, span))
    }

    pub(crate) fn told_task(&mut self, runner: ast::ExprId, param: &Type, made: ExprId) -> Checked<()> {
        let is_task = self.world.waits(param);
        let (ExprKind::Call(func, args) | ExprKind::Virtual(func, args)) = &self.tree[made].kind else {
            return Ok(());
        };
        if !is_task {
            return Ok(());
        }
        let (func, args) = (*func, args.clone());
        self.world.as_tasks.insert(func);
        let is_value = matches!(self.world.func(func).derived, Some((Derive::Call, _)));
        let runner = self.world.text(self.scope.unit, runner).to_owned();
        let span = self.tree[made].span;
        if let Some(own) = args.first().filter(|own| is_value && self.is_lent_function(**own)) {
            return self.lent_to_task(*own, &runner, span);
        }
        let lent = self.lent_args(func, &args, is_value);
        let (Some(first), func) = (lent.first(), self.world.func(func)) else {
            return Ok(());
        };
        let names: Vec<String> = lent.iter().map(|name| format!("`{name}`")).collect();
        let home = func.home.map(|home| format!("{}.", self.world.class_decls[home].decl.name));
        let (shown, help) = if is_value {
            let shown = self.world.input.sources.text(span).split('(').next().unwrap_or_default();
            let help =
                format!("write `own[...]` in the `Callable[...]` of `{shown}`, and hand `{first}` over");
            (shown.to_owned(), help)
        } else {
            let help = format!(
                "tasks share module values only: move `{first}` to the top of the file, or, when only this task uses it, take it as `{first}: own[...]`"
            );
            (format!("{}{}", home.unwrap_or_default(), func.name), help)
        };
        let text = format!(
            "`{runner}` runs `{shown}` as a task of its own, which cannot borrow {}: the caller could change it while the task waits",
            names.join(" and ")
        );
        self.fail_with(Code::InvalidAsync, span, text, Fix::help(help))
    }

    fn lent_args(&self, func: FuncId, args: &[ExprId], is_value: bool) -> Vec<Name> {
        let classes = &self.world.classes;
        let params = self.world.func(func).params.iter().flatten().zip(args).skip(usize::from(is_value));
        let lent = params.filter(|(param, arg)| {
            let is_free = classes.is_shared(&param.kind) && !classes.is_closure(&param.kind);
            param.mode != Mode::Keep && !is_free && !self.always_stands(**arg)
        });
        lent.map(|(param, arg)| if is_value { self.shown_read(*arg) } else { param.name.clone() }).collect()
    }

    fn lent_to_task(&mut self, own: ExprId, runner: &str, span: Span) -> Checked<()> {
        let name = self.shown_read(own);
        let text = format!(
            "`{runner}` runs `{name}` as a task of its own, which may outlive the function that the caller lends"
        );
        let help = || Fix::help(format!("take it as `{name}: own[...]`, so the caller hands it over"));
        let fix = self.world.contract(self.id, &name, "own").unwrap_or_else(help);
        self.fail_with(Code::InvalidAsync, span, text, fix)
    }

    pub(crate) fn shown_read(&self, made: ExprId) -> Name {
        match self.tree[made].kind {
            ExprKind::Local(local) => self.locals[large(local.0)].name.clone(),
            _ => self.world.input.sources.text(self.tree[made].span).into(),
        }
    }

    pub(crate) fn lambda_waits(&mut self, value: ast::ExprId, got: &Type) -> Checked<()> {
        let func = self.world.func(self.id);
        let is_lambda = &*func.name == LAMBDA;
        if !is_lambda || func.waits || !self.world.waits(got) {
            return Ok(());
        }
        let exprs = self.exprs;
        let args = match &exprs[value].kind {
            ast::ExprKind::Call(call) => call.args.as_slice(),
            _ => &[],
        };
        let values = &self.world.units[self.scope.unit].found;
        let is_plain = |id: &&ast::ExprId| match &exprs[**id].kind {
            ast::ExprKind::Lambda(_) => true,
            ast::ExprKind::Name(name) => self.names.contains_key(name) || values.value(name).is_none(),
            _ => self.is_constant(**id),
        };
        if let Some(worked) = args.iter().find(|id| !is_plain(id)) {
            let text = format!(
                "CPython works out `{}` when this lambda is called, before its coroutine is awaited",
                self.world.text(self.scope.unit, *worked)
            );
            let help = Fix::help("write an `async def` that works it out, and pass its name");
            return self.fail_with(Code::InvalidAsync, exprs[*worked].span, text, help);
        }
        self.world.func_mut(self.id).waits = true;
        self.answer = Some(got.clone());
        self.learned = true;
        Err(Failed)
    }

    fn always_stands(&self, made: ExprId) -> bool {
        match &self.tree[made].kind {
            ExprKind::Global(_) | ExprKind::Literal(_) => true,
            ExprKind::Into(of) | ExprKind::Field(of, _) | ExprKind::Member(of) | ExprKind::Refer(of, _) => {
                self.always_stands(*of)
            }
            _ => false,
        }
    }

    pub(crate) fn runs_whole(&self, func: types::FuncId) -> bool {
        let func = self.world.func(func);
        let exprs = &self.world.units[func.scope.unit].module.exprs;
        func.decl.is_some_and(|decl| has(exprs, &decl.decorators, "waits"))
    }

    pub(crate) fn unawaited(&mut self, made: ExprId) -> Checked<()> {
        let of = &self.tree[made].of;
        if !self.world.waits(of) || !matches!(self.tree[made].kind, ExprKind::Call(..)) {
            return Ok(());
        }
        let span = self.tree[made].span;
        let shown = self.world.input.sources.text(span).to_owned();
        if let (ExprKind::Call(func, _), true) =
            (&self.tree[made].kind, self.world.func(self.id).decl.is_none())
            && shown == "main()"
        {
            let text = "`main` is `async def`, so the guard runs `asyncio.run(main())`";
            return self.fail(Code::InvalidEntryPoint, self.world.func(*func).span, text);
        }
        let text = format!("`{shown}` makes a coroutine that nothing awaits");
        let help = format!("await it here, `await {shown}`, or start it as a task");
        self.fail_with(Code::InvalidAsync, span, text, Fix::help(help))
    }

    pub(crate) fn ends_with(&mut self, body: Vec<StmtKind>, value: ExprId, span: Span) -> ExprId {
        let ended = body.iter().filter_map(|kind| match kind {
            StmtKind::Set(local, _) if self.world.classes.is_iterator(&self.locals[large(local.0)].kind) => {
                Some(StmtKind::Delete(*local))
            }
            _ => None,
        });
        let ended: Vec<StmtKind> = ended.collect();
        let value = self.pointed_raw(value);
        let (kept, read) = self.kept(value);
        let mut body = body;
        body.push(StmtKind::Set(kept, value));
        body.extend(ended);
        self.blocked(body, read, span)
    }
}
