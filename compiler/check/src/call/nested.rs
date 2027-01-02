use std::collections::BTreeSet;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Function, Name, StmtKind};
use types::{ExprId, ExprKind, FuncId, FuncType, LocalId, Mode, ParamType, Start, Type};

use crate::call::args::Sent;
use crate::context::FnCx;
use crate::stmt::generators::GENEXPR;
use crate::{Checked, Failed};
use declare::class::classes::ClassInfo;
use declare::func::funcs::{Func, Key, State};
use declare::func::nested::Nested;
use declare::read::flow::{each_expr, each_stmt};
use declare::read::given::stored;

pub(crate) const LAMBDA: &str = "<lambda>";

pub(crate) fn nested_in<'a>(body: &'a [ast::Stmt], owner: FuncId) -> Vec<Nested<'a>> {
    let mut found = Vec::new();
    each_stmt(body, &mut |stmt| {
        if let StmtKind::Function(decl) = &stmt.kind {
            found.push(Nested { decl, span: stmt.span, owner });
        }
    });
    found
}

fn declared(body: &[ast::Stmt], is_wanted: fn(&StmtKind) -> Option<&Vec<Name>>) -> BTreeSet<Name> {
    let mut found = BTreeSet::new();
    each_stmt(body, &mut |stmt| found.extend(is_wanted(&stmt.kind).into_iter().flatten().cloned()));
    found
}

pub(crate) fn given_outside(body: &[ast::Stmt]) -> BTreeSet<Name> {
    declared(body, outer_names)
}

fn outer_names(kind: &StmtKind) -> Option<&Vec<Name>> {
    if let StmtKind::Nonlocal(names) = kind { Some(names) } else { None }
}

fn module_names(kind: &StmtKind) -> Option<&Vec<Name>> {
    if let StmtKind::Global(names) = kind { Some(names) } else { None }
}

pub(crate) fn told_inside(exprs: &ast::Exprs, body: &[ast::Stmt]) -> (BTreeSet<Name>, BTreeSet<Name>) {
    let (mut changed, mut used) = (BTreeSet::new(), BTreeSet::new());
    each_stmt(body, &mut |stmt| {
        if let StmtKind::Function(inner) = &stmt.kind {
            changed.extend(declared(&inner.body, outer_names));
            changed.extend(told_inside(exprs, &inner.body).0);
            used.extend(free_names(exprs, inner));
        }
    });
    each_expr(exprs, body, &mut |id| {
        if let Ast::Lambda(inner) = &exprs[id].kind {
            used.extend(free_names(exprs, inner));
        }
    });
    (changed, used)
}

fn own_names(exprs: &ast::Exprs, decl: &Function) -> BTreeSet<Name> {
    let outer = declared(&decl.body, outer_names);
    let mut own = stored(exprs, &decl.body);
    own.retain(|name| !outer.contains(name));
    own.extend(decl.params.iter().map(|param| param.name.clone()));
    own.extend(declared(&decl.body, module_names));
    each_stmt(&decl.body, &mut |stmt| {
        if let StmtKind::Function(inner) = &stmt.kind {
            own.insert(inner.name.clone());
        }
    });
    own
}

pub(crate) fn free_names(exprs: &ast::Exprs, decl: &Function) -> Vec<Name> {
    let mut used: Vec<Name> = Vec::new();
    let mut keep = |name: &Name| {
        if !used.contains(name) {
            used.push(name.clone());
        }
    };
    each_expr(exprs, &decl.body, &mut |id| match &exprs[id].kind {
        Ast::Name(name) => keep(name),
        Ast::Lambda(inner) => free_names(exprs, inner).iter().for_each(&mut keep),
        _ => {}
    });
    each_stmt(&decl.body, &mut |stmt| {
        if let StmtKind::Function(inner) = &stmt.kind {
            free_names(exprs, inner).iter().for_each(&mut keep);
        }
    });
    let own = own_names(exprs, decl);
    used.retain(|name| !own.contains(name));
    used
}

pub(crate) fn changed_outside(exprs: &ast::Exprs, body: &[ast::Stmt]) -> BTreeSet<Name> {
    let mut found = BTreeSet::new();
    each_stmt(body, &mut |stmt| {
        if let StmtKind::Function(inner) = &stmt.kind {
            found.extend(changed_by(exprs, inner));
        }
    });
    found
}

fn changed_by(exprs: &ast::Exprs, decl: &Function) -> BTreeSet<Name> {
    let mut found = declared(&decl.body, outer_names);
    let own = own_names(exprs, decl);
    found.extend(changed_outside(exprs, &decl.body).into_iter().filter(|name| !own.contains(name)));
    found
}

fn merged(found: Vec<(Name, Type, Mode)>) -> Vec<(Name, Type, Mode)> {
    let mut all: Vec<(Name, Type, Mode)> = Vec::new();
    for (name, kind, mode) in found {
        match all.iter_mut().find(|(known, ..)| *known == name) {
            Some(known) if mode == Mode::Change => known.2 = mode,
            Some(_) => {}
            None => all.push((name, kind, mode)),
        }
    }
    all
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn nested_named(&self, name: &str) -> Option<Nested<'a>> {
        self.nested.iter().rev().find(|nested| *nested.decl.name == *name).cloned()
    }

    fn captures(&mut self, wanted: &Nested<'a>) -> Checked<Vec<(Name, Type, Mode)>> {
        let exprs = self.exprs;
        let mut found: Vec<(Name, Type, Mode)> = Vec::new();
        for nested in self.reached_from(wanted) {
            let changed = changed_by(exprs, nested.decl);
            self.changes_no_global(&nested, &changed, wanted.span)?;
            for name in free_names(exprs, nested.decl) {
                let local = self.names.get(&name).filter(|_| self.nested_named(&name).is_none());
                let Some(local) = local else { continue };
                if nested.span != wanted.span && own_names(exprs, wanted.decl).contains(&name) {
                    return self.hidden_variable(&name, &nested.decl.name, wanted.span);
                }
                let kind = self.locals[large(local.0)].kind.clone();
                if kind.is_unknown() {
                    return Err(Failed);
                }
                let is_known = self.world.changing.contains(&(nested.span, name.clone()));
                let mode = if changed.contains(&name) || is_known { Mode::Change } else { Mode::Read };
                found.push((name, kind, mode));
            }
        }
        Ok(merged(found))
    }

    fn changes_no_global(
        &mut self,
        nested: &Nested<'a>,
        changed: &BTreeSet<Name>,
        span: Span,
    ) -> Checked<()> {
        if nested.decl.name.starts_with(GENEXPR) && changed.iter().any(|name| self.globals.contains(name)) {
            return self.unsupported("a generator expression that changes a module value", span);
        }
        Ok(())
    }

    fn reached_from(&self, wanted: &Nested<'a>) -> Vec<Nested<'a>> {
        let mut reached = vec![wanted.clone()];
        let mut at = 0;
        while at < reached.len() {
            let names = free_names(self.exprs, reached[at].decl);
            for other in names.iter().filter_map(|name| self.nested_named(name)) {
                if reached.iter().all(|known| known.span != other.span) {
                    reached.push(other);
                }
            }
            at += 1;
        }
        reached
    }

    fn only_wraps(&mut self, decl: &Function) -> Checked<bool> {
        let exprs = self.exprs;
        let [only] = decl.decorators[..] else {
            return Ok(decl.decorators.is_empty());
        };
        let Ast::Call(call) = &exprs[only].kind else {
            return Ok(false);
        };
        let root = ast::root_name(exprs, call.callee);
        let is_known =
            root.is_some_and(|root| !self.names.contains_key(root) && self.nested_named(root).is_none());
        let [of] = call.args[..] else {
            return Ok(false);
        };
        if !is_known
            || !declare::func::funcs::has(exprs, &[call.callee], "wraps")
            || exprs[of].name().is_none()
        {
            return Ok(false);
        }
        self.expr(of).map(|_| true)
    }

    pub(super) fn nested_function(
        &mut self,
        nested: &Nested<'a>,
        given: Option<&FuncType>,
    ) -> Checked<FuncId> {
        if !self.only_wraps(nested.decl)? {
            return self.unsupported("this kind of function inside a function", nested.span);
        }
        let captures = self.captures(nested)?;
        let is_lambda = nested.decl.name.starts_with('<');
        let wanted = given
            .map(|given| given.result.clone())
            .filter(|of| is_lambda && self.holds_known(of) && self.makes_object(nested.decl));
        let given: Vec<(Mode, Type)> = given.map_or(Vec::new(), |given| given.params.clone());
        let mut kinds: Vec<Type> = captures.iter().map(|(_, kind, _)| kind.clone()).collect();
        kinds.extend(given.iter().map(|(_, kind)| kind.clone()));
        kinds.extend(wanted.clone());
        let key = Key::Nested { owner: nested.owner, at: nested.span.start, kinds };
        if let Some(id) = self.world.made.get(&key) {
            return Ok(*id);
        }
        let mut scope = self.scope.clone();
        scope.own = self.world.func(nested.owner).scope.own.clone();
        let mut func = Func::written(scope, nested.decl, nested.span);
        func.around = self.nested.iter().filter(|known| known.owner <= nested.owner).cloned().collect();
        func.captured = captures.len();
        func.result = wanted;
        let id = self.world.push(key, func);
        let mut params: Vec<ParamType> = Vec::new();
        for (name, kind, mode) in captures {
            params.push(ParamType { name, kind, mode, passing: ast::Passing::Position, default: None });
        }
        if is_lambda {
            params.extend(self.lambda_params(nested, &given)?);
        } else {
            declare::func::signatures::collect(self.world, id);
            let Some(own) = self.world.func(id).params.clone() else {
                return Ok(id);
            };
            params.extend(own);
        }
        self.world.func_mut(id).params = Some(params);
        Ok(id)
    }

    fn makes_object(&self, decl: &ast::Function) -> bool {
        decl.answer().is_some_and(|made| match &self.exprs[made].kind {
            Ast::Call(call) => self.class_at(call.callee).is_some() || self.is_empty_display(made),
            _ => self.is_empty_display(made),
        })
    }

    fn holds_known(&self, of: &Type) -> bool {
        let info = of.class().map(|class| &self.world.infos[large(class.0)]);
        let is_held = |info: &ClassInfo| {
            let is_told = info.args.iter().any(|arg| !arg.is_unknown());
            is_told && !self.world.class_decls[info.decl].in_program() && info.calls.is_none()
        };
        info.is_some_and(is_held)
    }

    pub(super) fn made_by_expression(
        &mut self,
        nested: &Nested<'a>,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let made: Vec<Checked<ExprId>> = call.args.iter().map(|arg| self.read_later(*arg, span)).collect();
        let args = made.into_iter().collect::<Checked<Vec<ExprId>>>()?;
        let mode = |of: &Type| if self.world.classes.is_iterator(of) { Mode::Keep } else { Mode::Read };
        let params = args.iter().map(|arg| self.of(*arg)).map(|of| (mode(&of), of)).collect();
        let id = self.nested_function(nested, Some(&FuncType { params, result: Type::None }))?;
        let made = args.into_iter().map(Some).collect();
        self.invoke(id, Sent { own: None, call, made }, span)
    }

    fn read_later(&mut self, arg: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.iterating(arg)?;
        let is_named = self.scope.in_program() && !matches!(self.exprs[arg].kind, Ast::Call(_));
        if is_named && self.world.classes.is_iterator(&self.of(made)) {
            let shown = self.world.input.sources.text(span);
            let name = self.world.text(self.scope.unit, arg);
            let text = format!("`{shown}` cannot use the iterator `{name}`");
            let help = format!("loop over `{name}` itself, or make a list of its items first");
            return self.fail_with(Code::PinnedIterator, span, text, Fix::help(help));
        }
        Ok(made)
    }

    fn lambda_params(&mut self, nested: &Nested<'a>, given: &[(Mode, Type)]) -> Checked<Vec<ParamType>> {
        let mut found = Vec::new();
        for (at, param) in nested.decl.params.iter().enumerate() {
            let default = param.default.map(|id| match &self.exprs[id].kind {
                Ast::Literal(value) => Ok(value.clone()),
                _ => self.unsupported("this default of a lambda", param.span),
            });
            let default = default.transpose()?;
            let (mode, kind) = match (given.get(at), &default) {
                (Some(given), _) => given.clone(),
                (None, Some(value)) => (Mode::Read, declare::func::signatures::literal_type(value)),
                (None, None) => {
                    let (takes, gets) = (nested.decl.params.len(), given.len());
                    let text = format!("this lambda takes {takes} argument(s), and its place gives {gets}");
                    return self.fail(Code::InvalidArgumentType, nested.span, text);
                }
            };
            let default = default.map(Start::Literal);
            found.push(ParamType { name: param.name.clone(), kind, mode, passing: param.passing, default });
        }
        Ok(found)
    }

    pub(super) fn captured_by(&mut self, id: FuncId, span: Span) -> Checked<Vec<(ExprId, Mode)>> {
        let count = self.world.func(id).captured;
        if count == 0 {
            return Ok(Vec::new());
        }
        self.world.function(id);
        let is_running = self.world.func(id).state == State::Running;
        self.world.func_mut(id).is_met |= is_running && id != self.id;
        let params = self.world.func(id).params.clone().ok_or(Failed)?;
        let mut found = Vec::new();
        let mut is_new = false;
        for param in params.into_iter().take(count) {
            let Some(local) = self.names.get(&param.name).copied() else {
                let text = format!("`{}` is used before it is assigned", param.name);
                return self.fail(Code::UnboundVariable, span, text);
            };
            let told = self.world.told.remove(&(id, param.name));
            let value = self.add(ExprKind::Local(local), param.kind, span);
            is_new |= told.is_some_and(|told| self.learn_from(value, &told));
            if param.mode == Mode::Change {
                self.changeable(value)?;
                self.changed(value);
            }
            found.push((value, param.mode));
        }
        if is_new { Err(Failed) } else { Ok(found) }
    }

    pub(crate) fn tells_owner(&mut self, local: LocalId, kind: &Type) -> bool {
        let func = self.world.func(self.id);
        if large(local.0) >= func.captured {
            return false;
        }
        let key = (self.id, self.locals[large(local.0)].name.clone());
        let known = self.world.told.get(&key);
        if known.is_none_or(|known| self.world.is_closer(kind, known)) {
            self.world.told.insert(key, kind.clone());
        }
        true
    }

    pub(crate) fn changes_captured(&mut self, at: usize) -> bool {
        let func = self.world.func_mut(self.id);
        if at >= func.captured {
            return false;
        }
        let (span, is_met) = (func.span, func.is_met);
        let Some(param) = func.params.as_mut().and_then(|params| params.get_mut(at)) else {
            return false;
        };
        param.mode = Mode::Change;
        let name = param.name.clone();
        self.world.changing.insert((span, name));
        let owner = self.nested.iter().find(|nested| nested.span == span).map(|nested| nested.owner);
        if let Some(owner) = owner.filter(|_| is_met) {
            self.world.again.insert(owner);
        }
        self.learned = true;
        true
    }

    pub(crate) fn check_nested(&mut self) {
        let own: Vec<Nested> = self.nested.iter().filter(|nested| nested.owner == self.id).cloned().collect();
        for nested in own {
            let is_made = self.world.made.keys().any(
                |key| matches!(key, Key::Nested { owner, at, .. } if *owner == self.id && *at == nested.span.start),
            );
            let is_told = nested.decl.name.starts_with(GENEXPR);
            if !is_made
                && !is_told
                && let Ok(id) = self.nested_function(&nested, None)
            {
                self.world.function(id);
            }
        }
    }
}
