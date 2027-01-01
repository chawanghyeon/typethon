use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ExprId, ExprKind, FuncId, Function, Hold, Local, LocalId, Mode, Stmt, StmtKind, Tree, Type};

use crate::evidence::literal_result;
use crate::flow::each_expr;
use crate::funcs::Scope;
use crate::generators::Yields;
use crate::given::stored;
use crate::narrow::Narrowed;
use crate::nested::{Nested, changed_outside, nested_in, told_inside};
use crate::protocols::is_empty;
use crate::regions::apart;
use crate::signatures::{QUOTED, TOLD, result_fix};
use crate::sources::Reading;
use crate::turns::{LostOver, Turns};
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) type Hints = BTreeMap<u32, Type>;

pub(crate) struct FnCx<'w, 'a> {
    pub(crate) world: &'w mut World<'a>,
    pub(crate) id: FuncId,
    pub(crate) scope: Scope,
    pub(crate) exprs: &'a ast::Exprs,
    pub(crate) body: &'a [ast::Stmt],
    pub(crate) tree: Tree,
    pub(crate) locals: Vec<Local>,
    pub(crate) names: BTreeMap<Name, LocalId>,
    pub(crate) stored: BTreeSet<Name>,
    pub(crate) globals: BTreeSet<Name>,
    pub(crate) unread: BTreeSet<Name>,
    pub(crate) loops: usize,
    pub(crate) caught: Vec<LocalId>,
    pub(crate) clause: Option<(ExprId, LocalId)>,
    pub(crate) narrowed: Narrowed,
    pub(crate) inside: (BTreeSet<Name>, BTreeSet<Name>),
    pub(crate) guards: Vec<Narrowed>,
    pub(crate) turns: Vec<Turns>,
    pub(crate) lost_over: LostOver,
    pub(crate) reading: Reading,
    pub(crate) reached: bool,
    pub(crate) wanted: Option<Type>,
    pub(crate) hints: Hints,
    pub(crate) origins: BTreeMap<LocalId, Vec<ExprId>>,
    pub(crate) changed: BTreeMap<LocalId, Span>,
    pub(crate) constants: Vec<(usize, Name)>,
    pub(crate) looped: Option<Span>,
    pub(crate) until: usize,
    pub(crate) written: BTreeSet<LocalId>,
    pub(crate) learned: bool,
    pub(crate) modes: Vec<Mode>,
    pub(crate) retyped: BTreeSet<Name>,
    pub(crate) nested: Vec<Nested<'a>>,
    pub(crate) changed_inside: BTreeSet<Name>,
    pub(crate) lends_value: bool,
    pub(crate) returning: bool,
    pub(crate) iterates: bool,
    pub(crate) sought: Option<(crate::narrow::Spot, Type)>,
    pub(crate) starting: Option<(ast::ExprId, Option<usize>)>,
    pub(crate) only_waits: bool,
    pub(crate) unpacks: bool,
    pub(crate) alone: Option<ast::ExprId>,
    pub(crate) empty: BTreeSet<u32>,
    pub(crate) put: BTreeSet<crate::narrow::Spot>,
    pub(crate) reads_mixed: bool,
    pub(crate) yields: Option<Yields>,
    pub(crate) before: Vec<Stmt>,
    pub(crate) made: Option<LocalId>,
    pub(crate) told: Option<[ExprId; 2]>,
    pub(crate) known: BTreeMap<ExprId, Type>,
    pub(crate) tested: BTreeMap<ExprId, Type>,
    pub(crate) apart: BTreeSet<Name>,
    pub(crate) active: BTreeSet<Name>,
    pub(crate) past: BTreeMap<Name, LocalId>,
    pub(crate) leaves: Option<(LocalId, ExprId)>,
    pub(crate) answer: Option<Type>,
}

impl<'w, 'a> FnCx<'w, 'a> {
    pub(crate) fn new(world: &'w mut World<'a>, id: FuncId) -> Self {
        let func = world.func(id);
        let (scope, body) = (func.scope.clone(), func.body);
        let exprs = &world.units[scope.unit].module.exprs;
        let mut nested = func.around.clone();
        nested.extend(nested_in(body, id));
        let mut stored = stored(exprs, body);
        let changed_inside = changed_outside(exprs, body);
        stored.extend(changed_inside.iter().cloned());
        Self {
            world,
            id,
            scope,
            exprs,
            body,
            tree: Tree::default(),
            locals: Vec::new(),
            names: BTreeMap::new(),
            stored,
            globals: BTreeSet::new(),
            unread: crate::flow::unread(exprs, body),
            loops: 0,
            caught: Vec::new(),
            clause: None,
            narrowed: Narrowed::new(),
            inside: (BTreeSet::new(), BTreeSet::new()),
            guards: Vec::new(),
            turns: Vec::new(),
            lost_over: LostOver::new(),
            reading: Reading::default(),
            reached: true,
            wanted: None,
            hints: Hints::new(),
            origins: BTreeMap::new(),
            changed: BTreeMap::new(),
            constants: Vec::new(),
            looped: None,
            until: usize::MAX,
            written: BTreeSet::new(),
            learned: false,
            modes: Vec::new(),
            retyped: BTreeSet::new(),
            nested,
            changed_inside,
            lends_value: false,
            returning: false,
            iterates: false,
            sought: None,
            starting: None,
            only_waits: false,
            unpacks: false,
            alone: None,
            empty: BTreeSet::new(),
            put: BTreeSet::new(),
            reads_mixed: false,
            yields: None,
            before: Vec::new(),
            made: None,
            told: None,
            known: BTreeMap::new(),
            tested: BTreeMap::new(),
            apart: BTreeSet::new(),
            active: BTreeSet::new(),
            past: BTreeMap::new(),
            leaves: None,
            answer: None,
        }
    }

    pub(crate) fn checked(world: &mut World<'a>, id: FuncId) -> Option<Function> {
        let (before, result) = (world.errors.len(), world.func(id).result.clone());
        let lost = world.lost;
        let (mut hints, mut lost_over, mut answer) = (Hints::new(), LostOver::new(), result);
        let mut keeps = false;
        loop {
            let mut cx = FnCx::new(world, id);
            cx.answer.clone_from(&answer);
            cx.hints = std::mem::take(&mut hints);
            cx.reading.keeps = keeps;
            cx.lost_over = std::mem::take(&mut lost_over);
            cx.yields = cx.generator();
            cx.inside = told_inside(cx.exprs, cx.body);
            cx.apart = apart(cx.exprs, cx.body, &cx.inside);
            cx.apart.retain(|name| !cx.world.funcs[large(id.0)].loads.contains(name));
            cx.params();
            cx.world.func_mut(id).is_vague = false;
            let body = cx.whole();
            cx.falls_off();
            let is_again = cx.world.again.remove(&id);
            keeps |= cx.keeps_read(before);
            let is_whole = !cx.learned && !is_again && cx.world.errors.len() == before;
            if !cx.learned && !is_again && !(is_whole && cx.settles_empty()) {
                if cx.world.errors.len() == before {
                    cx.still_open();
                }
                let result = cx.settled(before);
                cx.note_broken(before);
                return cx.finished(before, body, result);
            }
            (hints, lost_over, answer) = (cx.hints, cx.lost_over, cx.answer);
            world.errors.truncate(before);
            world.lost = lost;
            world.forget_nested(id);
            world.func_mut(id).result.clone_from(&answer);
        }
    }

    fn keeps_read(&mut self, before: usize) -> bool {
        let is_lost = !self.learned && self.reading.is_used && self.world.errors.len() > before;
        self.learned |= is_lost;
        is_lost
    }

    fn whole(&mut self) -> Vec<Stmt> {
        if self.world.func(self.id).decl.is_none() {
            let found = &self.world.units[self.scope.unit].found;
            let loads = &self.world.func(self.id).loads;
            let is_global = |name: &&Name| found.value(name).is_some() && !loads.contains(name);
            self.globals = self.stored.iter().filter(is_global).cloned().collect();
        }
        if let Some(derived) = self.world.func(self.id).derived.clone() {
            return self.derived(derived);
        }
        if let Some(adapt) = self.world.func(self.id).adapts.clone() {
            return self.adapted(&adapt);
        }
        self.declare_globals(self.body);
        if self.is_left_open() {
            let span = self.world.func(self.id).span;
            self.reached = false;
            let made = self.never_body(span).unwrap_or_default();
            return made.into_iter().map(|kind| Stmt { kind, span }).collect();
        }
        let mut made = self.block(self.body);
        if !self.learned {
            self.check_nested();
        }
        made.extend(self.loaded());
        made
    }

    pub(crate) fn is_left_open(&self) -> bool {
        let func = self.world.func(self.id);
        let is_open = func.has(self.exprs, "abstractmethod")
            || func.home.is_some_and(|home| self.world.is_protocol(home));
        is_open && is_empty(self.exprs, self.body)
    }

    pub(crate) fn learn(&mut self, at: Span, kind: Type) -> bool {
        let known = self.hints.get(&at.start);
        let is_new = known.is_none_or(|known| *known != kind && self.world.is_closer(&kind, known));
        if is_new {
            self.hints.insert(at.start, kind);
            self.learned = true;
        }
        is_new
    }

    pub(crate) fn own_made(&mut self, span: Span) -> Option<ExprId> {
        let made = self.made?;
        let own = self.locals[large(made.0)].kind.clone();
        Some(self.add(ExprKind::Local(made), own, span))
    }

    fn finished(mut self, errors: usize, body: Vec<Stmt>, result: Type) -> Option<Function> {
        if self.world.errors.len() > errors {
            return None;
        }
        let mut whole = std::mem::take(&mut self.before);
        let gives = self.yields.take().map(|yields| yields.gives.unwrap_or(Type::None));
        if gives.is_some() {
            whole.push(Stmt { kind: StmtKind::Yield(None, None), span: self.world.func(self.id).span });
        }
        whole.extend(body);
        let is_async = self.world.func(self.id).is_async();
        let stops =
            gives.as_ref().map(|gives| self.world.stops(is_async, *gives == Type::None)).unwrap_or_default();
        let span = self.world.func(self.id).span;
        if let Some(value) = self.own_made(span) {
            whole.push(Stmt { kind: StmtKind::Return(Some(value)), span });
        }
        Some(Function {
            id: self.id,
            locals: self.locals,
            params: self.modes,
            result,
            gives,
            stops,
            lends: self.world.func(self.id).lends,
            makes: self.made,
            tree: self.tree,
            body: whole,
        })
    }

    pub(crate) fn run_values(mut self) -> Option<Function> {
        let before = self.world.errors.len();
        let body = self.module_values();
        self.finished(before, body, Type::None)
    }

    fn params(&mut self) {
        let func = self.world.func(self.id);
        let (params, span) = (func.params.clone().unwrap_or_default(), func.span);
        let makes = func.makes();
        let (mut copied, mut walkers) = (Vec::new(), Vec::new());
        for param in params {
            let is_register = param.kind.is_register();
            let hold = match param.mode {
                Mode::Keep => Hold::Own,
                Mode::Read if is_register => Hold::Lent,
                _ => Hold::Ref,
            };
            let copies = self.outlives(&param.kind, param.mode)
                || (hold != Hold::Ref && self.stored.contains(&param.name));
            let local = self.held(&param.name, param.kind.clone(), span, hold);
            self.modes.push(param.mode);
            walkers.push((param.clone(), local));
            if copies {
                copied.push((param.name, param.kind, local));
            } else {
                self.names.insert(param.name, local);
            }
        }
        for (name, kind, from) in copied {
            let value = self.add(ExprKind::Local(from), kind.clone(), span);
            let into = self.local(&name, kind, span);
            self.names.insert(name, into);
            self.before.push(Stmt { kind: StmtKind::Set(into, value), span });
        }
        for (param, local) in walkers {
            self.walker((&param.name, &param.kind, param.mode), local, span);
        }
        if makes {
            self.own_object(span);
        }
    }

    fn without_fields(&mut self, local: LocalId, span: Span) {
        let own = self.locals[large(local.0)].kind.clone();
        let is_empty = own.class().is_some_and(|class| self.world.classes[class].fields.is_empty());
        let mut calls_base = false;
        let body = self.world.func(self.id).decl.map(|decl| &decl.body[..]).unwrap_or_default();
        each_expr(self.exprs, body, &mut |id| {
            calls_base |= matches!(&self.exprs[id].kind, Ast::Name(name) if &**name == "super");
        });
        if is_empty && !calls_base {
            let made = self.add(ExprKind::Make(Vec::new()), own, span);
            self.before.push(Stmt { kind: StmtKind::Set(local, made), span });
        }
    }

    fn own_object(&mut self, span: Span) {
        let decl = self.world.func(self.id).decl;
        let name = decl.and_then(|decl| decl.params.first()).map(|param| param.name.clone());
        if let (Some(own), Some(name)) = (self.scope.own.clone(), name) {
            let local = self.local(&name, own, span);
            self.names.insert(name, local);
            self.made = Some(local);
            self.told_first(local, span);
            self.without_fields(local, span);
        }
    }

    fn told_first(&mut self, own: LocalId, span: Span) {
        let is_told = self.world.func(self.id).is_told;
        let kind = self.locals[large(own.0)].kind.clone();
        for name in [TOLD, QUOTED].into_iter().filter(|_| is_told) {
            let Some(from) = self.names.get(name).copied() else {
                continue;
            };
            let of = self.locals[large(from.0)].kind.clone();
            let field = usize::from(name == QUOTED);
            let own = self.add(ExprKind::Local(own), kind.clone(), span);
            let into = self.add(ExprKind::Field(own, field), of.clone(), span);
            let value = self.add(ExprKind::Local(from), of, span);
            self.before.push(Stmt { kind: StmtKind::Store(into, value), span });
        }
        if is_told {
            let own = self.add(ExprKind::Local(own), kind, span);
            let empty = self.told_nothing(own, span).unwrap_or_default();
            self.before.extend(empty.into_iter().map(|kind| Stmt { kind, span }));
        }
    }

    fn outlives(&self, of: &Type, mode: Mode) -> bool {
        let classes = &self.world.classes;
        let is_own = self.modes.is_empty() && self.world.func(self.id).adapts.is_some();
        let is_kept = classes.is_shared(of) && (is_own || !classes.is_closure(of));
        self.yields.is_some() && mode == Mode::Read && is_kept && classes.needs_drop(of)
    }

    fn settled(&mut self, before: usize) -> Type {
        let ends = self.reached && self.world.errors.len() == before;
        if self.made.is_some() {
            return self.world.func(self.id).result.clone().unwrap_or(Type::Unknown);
        }
        if let Some(yields) = &self.yields {
            let gives = yields.gives.clone().unwrap_or(Type::None);
            let made = self.world.iterator(gives, yields.result.clone()).unwrap_or(Type::Unknown);
            self.world.func_mut(self.id).result.get_or_insert(made);
        }
        let answers = self.yields.as_ref().map(|yields| yields.result.clone());
        let is_done = self.yields.as_ref().is_some_and(|yields| yields.delegates);
        let func = self.world.func_mut(self.id);
        let known = func.result.get_or_insert(Type::None).clone();
        let result = answers.unwrap_or(known);
        if ends && !is_done && !matches!(result, Type::None | Type::Unknown) {
            let text = format!("`{}` can reach its end without returning a value", func.name);
            let mut found = Diagnostic::new(Code::InvalidReturnType, func.span, text);
            found.fix = self.world.none_at_end(self.id, &result);
            self.world.errors.push(found);
        }
        result
    }

    pub(crate) fn held(&mut self, name: &Name, kind: Type, span: Span, hold: Hold) -> LocalId {
        self.locals.push(Local { name: name.clone(), kind, span, hold });
        LocalId(small(self.locals.len() - 1))
    }

    pub(crate) fn local(&mut self, name: &Name, kind: Type, span: Span) -> LocalId {
        self.held(name, kind, span, Hold::Own)
    }

    pub(crate) fn hidden(&mut self, kind: Type, span: Span) -> LocalId {
        self.local(&Name::from(""), kind, span)
    }

    pub(crate) fn fail<T>(&mut self, code: Code, span: Span, text: impl Into<String>) -> Checked<T> {
        self.world.error(code, span, text);
        Err(Failed)
    }

    pub(crate) fn fail_with<T>(
        &mut self,
        code: Code,
        span: Span,
        text: impl Into<String>,
        fix: Fix,
    ) -> Checked<T> {
        self.world.error_with(code, span, text, fix);
        Err(Failed)
    }

    pub(crate) fn unsupported<T>(&mut self, what: &str, span: Span) -> Checked<T> {
        self.fail(Code::UnsupportedSyntax, span, format!("typethon does not have {what} yet"))
    }

    pub(crate) fn add(&mut self, kind: ExprKind, of: Type, span: Span) -> ExprId {
        if let ExprKind::Call(func, args) | ExprKind::Virtual(func, args) = &kind
            && self.runs_program(*func, args)
        {
            self.values_may_change();
        }
        match &of {
            Type::Lent(inner) | Type::To(inner) => {
                let made = self.tree.add(kind, of.clone(), span);
                self.add(ExprKind::Member(made), (**inner).clone(), span)
            }
            Type::Part(part) => {
                let made = self.tree.add(kind, part.of.clone(), span);
                self.known.insert(made, of);
                made
            }
            _ => self.tree.add(kind, of, span),
        }
    }

    pub(crate) fn of(&self, id: ExprId) -> Type {
        self.tree[id].of.clone()
    }

    pub(crate) fn kept(&mut self, value: ExprId) -> (LocalId, ExprId) {
        let (of, span) = (self.slot(value), self.tree[value].span);
        let local = self.hidden(of.clone(), span);
        (local, self.add(ExprKind::Local(local), of, span))
    }

    pub(crate) fn lent(&mut self, value: ExprId) -> (LocalId, ExprId) {
        let (local, read) = self.kept(value);
        let of = self.of(value);
        let is_counted = of.class().is_some_and(|class| self.world.classes[class].counts.is_some());
        if is_counted || self.world.is_any(&of) || !self.world.classes.is_shared(&of) {
            self.locals[large(local.0)].hold = Hold::Ref;
        }
        (local, read)
    }

    pub(crate) fn result_of(&mut self, id: FuncId, at: Span) -> Checked<Type> {
        if let Some(result) = self.world.loaded_result(id) {
            return Ok(result);
        }
        let func = self.world.at_least_checked(id);
        if let Some(result) = &func.result {
            return if result.is_unknown() { Err(Failed) } else { Ok(result.clone()) };
        }
        let Some(decl) = func.decl.filter(|_| func.params.is_some()) else {
            return Err(Failed);
        };
        let name = &func.name;
        let text = format!(
            "`{name}` is used before a `return` of its own gives its type, so its return type is not known here"
        );
        let body = func.body;
        let shown =
            literal_result(&self.world.units[self.world.func(id).scope.unit].module.exprs, body, false);
        self.world.func_mut(id).result = Some(Type::Unknown);
        match shown {
            Some(result) => {
                self.fail_with(Code::MissingAnnotation, at, text, result_fix(decl.signature_end, &result))
            }
            None => self.fail_with(Code::MissingAnnotation, at, text, Fix::help("write the type it returns")),
        }
    }
}
