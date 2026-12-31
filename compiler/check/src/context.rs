use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as AstKind, Name, PatternKind, StmtKind as Ast};
use types::{ExprId, ExprKind, FuncId, Function, Hold, Local, LocalId, Mode, Stmt, StmtKind, Tree, Type};

use crate::evidence::literal_result;
use crate::flow::{each_expr, each_stmt};
use crate::funcs::{Scope, has};
use crate::generators::Yields;
use crate::narrow::{Known, Narrowed};
use crate::nested::{Nested, changed_outside, nested_in, told_inside};
use crate::signatures::{QUOTED, TOLD, result_fix};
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
    pub(crate) loops: usize,
    pub(crate) caught: Vec<LocalId>,
    pub(crate) narrowed: Narrowed,
    pub(crate) inside: (BTreeSet<Name>, BTreeSet<Name>),
    pub(crate) narrow_after: Known,
    pub(crate) reached: bool,
    pub(crate) wanted: Option<Type>,
    pub(crate) hints: Hints,
    pub(crate) origins: BTreeMap<LocalId, ExprId>,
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
    pub(crate) wraps: Option<usize>,
    pub(crate) only_waits: bool,
    pub(crate) yields: Option<Yields>,
    pub(crate) before: Vec<Stmt>,
    made: Option<LocalId>,
    pub(crate) told: Option<[ExprId; 2]>,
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
            loops: 0,
            caught: Vec::new(),
            narrowed: Narrowed::new(),
            inside: (BTreeSet::new(), BTreeSet::new()),
            narrow_after: Known::new(),
            reached: true,
            wanted: None,
            hints: Hints::new(),
            origins: BTreeMap::new(),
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
            wraps: None,
            only_waits: false,
            yields: None,
            before: Vec::new(),
            made: None,
            told: None,
        }
    }

    pub(crate) fn checked(world: &mut World<'a>, id: FuncId) -> Option<Function> {
        let (before, result) = (world.errors.len(), world.func(id).result.clone());
        let lost = world.lost;
        let mut hints = Hints::new();
        loop {
            let mut cx = FnCx::new(world, id);
            cx.hints = std::mem::take(&mut hints);
            cx.yields = cx.generator();
            cx.inside = told_inside(cx.exprs, cx.body);
            cx.params();
            let body = cx.whole();
            let is_again = cx.world.again.remove(&id);
            let is_whole = !cx.learned && !is_again && cx.world.errors.len() == before;
            if !cx.learned && !is_again && !(is_whole && cx.settles_empty()) {
                if cx.world.errors.len() == before {
                    cx.still_open();
                }
                let result = cx.settled();
                return cx.finished(before, body, result);
            }
            hints = cx.hints;
            world.errors.truncate(before);
            world.lost = lost;
            world.forget_nested(id);
            world.func_mut(id).result.clone_from(&result);
        }
    }

    fn whole(&mut self) -> Vec<Stmt> {
        if self.world.func(self.id).decl.is_none() {
            let found = &self.world.units[self.scope.unit].found;
            self.globals = self.stored.iter().filter(|n| found.value(n).is_some()).cloned().collect();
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
        let made = self.block(self.body);
        if !self.learned {
            self.check_nested();
        }
        made
    }

    fn is_left_open(&self) -> bool {
        let func = self.world.func(self.id);
        let is_empty = |stmt: &ast::Stmt| match &stmt.kind {
            Ast::Pass => true,
            Ast::Expr(id) => {
                matches!(self.exprs[*id].kind, AstKind::Ellipsis | AstKind::Literal(ast::Literal::Str(_)))
            }
            _ => false,
        };
        let is_open = func.has(self.exprs, "abstractmethod")
            || func.home.is_some_and(|home| {
                let class = &self.world.class_decls[home];
                let exprs = &self.world.units[class.unit].module.exprs;
                has(exprs, &class.decl.bases, "Protocol")
            });
        is_open && self.body.iter().all(is_empty)
    }

    pub(crate) fn learn(&mut self, at: Span, kind: Type) -> bool {
        let is_new = self.hints.get(&at.start) != Some(&kind);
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
        let is_async = self.world.func(self.id).decl.is_some_and(|decl| decl.is_async);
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
                || (hold == Hold::Lent && self.stored.contains(&param.name));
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

    fn own_object(&mut self, span: Span) {
        let decl = self.world.func(self.id).decl;
        let name = decl.and_then(|decl| decl.params.first()).map(|param| param.name.clone());
        if let (Some(own), Some(name)) = (self.scope.own.clone(), name) {
            let local = self.local(&name, own, span);
            self.names.insert(name, local);
            self.made = Some(local);
            self.told_first(local, span);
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
        self.yields.is_some() && mode == Mode::Read && classes.is_shared(of) && classes.needs_drop(of)
    }

    fn settled(&mut self) -> Type {
        let ends = self.reached;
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
            let span = func.span;
            self.world.error(Code::InvalidReturnType, span, text);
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
        let made = self.tree.add(kind, of.clone(), span);
        match of {
            Type::Lent(inner) => self.tree.add(ExprKind::Member(made), (*inner).clone(), span),
            _ => made,
        }
    }

    pub(crate) fn of(&self, id: ExprId) -> Type {
        self.tree[id].of.clone()
    }

    pub(crate) fn kept(&mut self, value: ExprId) -> (LocalId, ExprId) {
        let (of, span) = (self.of(value), self.tree[value].span);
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

fn given_in(exprs: &ast::Exprs, id: ast::ExprId, found: &mut BTreeSet<Name>) {
    if let AstKind::Named(target, _) = &exprs[id].kind {
        names_in(exprs, *target, found);
    }
}

pub(crate) fn given_by(exprs: &ast::Exprs, whole: &[ast::ExprId]) -> Vec<Name> {
    let mut found = BTreeSet::new();
    whole.iter().for_each(|id| crate::flow::walk(exprs, *id, &mut |id| given_in(exprs, id, &mut found)));
    found.into_iter().collect()
}

pub(crate) fn stored(exprs: &ast::Exprs, body: &[ast::Stmt]) -> BTreeSet<Name> {
    let mut found = BTreeSet::new();
    each_expr(exprs, body, &mut |id| given_in(exprs, id, &mut found));
    each_stmt(body, &mut |stmt| {
        let targets = match &stmt.kind {
            Ast::Assign(targets, _) => targets.clone(),
            Ast::Annotated { target, .. } | Ast::Augmented(target, ..) | Ast::For { target, .. } => {
                vec![*target]
            }
            _ => Vec::new(),
        };
        targets.into_iter().for_each(|target| names_in(exprs, target, &mut found));
        match &stmt.kind {
            Ast::Try(tried) => {
                found.extend(tried.handlers.iter().filter_map(|handler| handler.name.clone()));
            }
            Ast::Match(_, cases) => {
                cases.iter().for_each(|case| captures(&case.pattern, &mut found));
            }
            Ast::With { items, .. } => {
                let targets = items.iter().filter_map(|(_, target)| *target);
                targets.for_each(|target| names_in(exprs, target, &mut found));
            }
            _ => {}
        }
    });
    found
}

fn captures(pattern: &ast::Pattern, found: &mut BTreeSet<Name>) {
    let inner: Vec<&ast::Pattern> = match &pattern.kind {
        PatternKind::Capture(name, inner) => {
            found.extend(name.clone());
            inner.iter().map(|inner| &**inner).collect()
        }
        PatternKind::Star(name) => {
            found.extend(name.clone());
            Vec::new()
        }
        PatternKind::Mapping(rows, rest) => {
            found.extend(rest.clone());
            rows.iter().map(|(_, value)| value).collect()
        }
        PatternKind::Class { args, named, .. } => {
            args.iter().chain(named.iter().map(|(_, value)| value)).collect()
        }
        PatternKind::Or(all) | PatternKind::Sequence(all) => all.iter().collect(),
        PatternKind::Value(_) => Vec::new(),
    };
    inner.into_iter().for_each(|inner| captures(inner, found));
}

pub(crate) fn names_in(exprs: &ast::Exprs, target: ast::ExprId, found: &mut BTreeSet<Name>) {
    match &exprs[target].kind {
        AstKind::Name(name) => {
            found.insert(name.clone());
        }
        AstKind::Tuple(all) | AstKind::List(all) => {
            all.iter().for_each(|one| names_in(exprs, *one, found));
        }
        AstKind::Star(of) => names_in(exprs, *of, found),
        _ => {}
    }
}
