use types::syntax::diagnostics::{Applies, Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Binary, ExprKind as AstKind, Name, StmtKind as Ast};
use types::{ExprId, ExprKind, Hold, LocalId, StmtKind, Type};

use crate::context::FnCx;
use crate::flow::each_expr;
use crate::kinds::{annotated, iterator};
use crate::signatures::as_float;
use crate::{Checked, Failed};

pub(crate) struct Given {
    pub(crate) made: ExprId,
    pub(crate) written: ast::ExprId,
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn store(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::Assign(targets, value) => self.assign(targets, *value, stmt.span),
            Ast::Annotated { target, annotation, value } => {
                if !matches!(self.exprs[*target].kind, AstKind::Name(_)) {
                    let Some(value) = value else {
                        return Ok(Vec::new());
                    };
                    return self.assign(std::slice::from_ref(target), *value, stmt.span);
                }
                let scope = self.scope.clone();
                let kind = match iterator(self.world, &scope, *annotation) {
                    Some(kind) => kind?,
                    None => annotated(self.world, &scope, *annotation)?,
                };
                self.declare(*target, kind, *value)
            }
            Ast::Augmented(target, op, value) => self.augmented(*target, *op, *value, stmt.span),
            _ => Err(Failed),
        }
    }

    pub(crate) fn set_made(
        &mut self,
        target: ast::ExprId,
        made: ExprId,
        written: ast::ExprId,
    ) -> Checked<Vec<StmtKind>> {
        self.set(target, &Given { made, written })
    }

    fn assign(&mut self, targets: &[ast::ExprId], value: ast::ExprId, span: Span) -> Checked<Vec<StmtKind>> {
        let wanted = targets.first().and_then(|target| self.wanted_in(*target, value));
        self.iterates = matches!(self.exprs[value].kind, AstKind::Call(_));
        if let Some(done) = self.exchanged(targets, value, wanted.as_ref(), span)? {
            return Ok(done);
        }
        let made = self.expected(value, wanted.as_ref())?;
        if let [target] = targets {
            return self.set(*target, &Given { made, written: value });
        }
        let of = self.of(made);
        if !self.world.classes.is_shared(&of) {
            let text = "one value cannot have two names that each own it";
            let fix = Fix::help("write one assignment for each name");
            return self.fail_with(Code::SharedReference, span, text, fix);
        }
        let (kept, _) = self.kept(made);
        let mut out = vec![StmtKind::Set(kept, made)];
        for target in targets {
            let made = self.add(ExprKind::Local(kept), of.clone(), span);
            out.extend(self.set(*target, &Given { made, written: value })?);
        }
        Ok(out)
    }

    fn wanted_in(&mut self, target: ast::ExprId, value: ast::ExprId) -> Option<Type> {
        match (&self.exprs[target].kind, &self.exprs[value].kind) {
            (AstKind::Tuple(all), AstKind::Tuple(given)) if all.len() == given.len() => {
                let parts = all.iter().map(|one| self.wanted_by(*one).unwrap_or(Type::Unknown));
                Some(Type::Tuple(parts.collect()))
            }
            _ => self.wanted_by(target),
        }
    }

    fn wanted_by(&mut self, target: ast::ExprId) -> Option<Type> {
        let before = self.world.errors.len();
        let found = match &self.exprs[target].kind {
            AstKind::Name(name) => match self.names.get(name) {
                Some(local) => Some(self.locals[large(local.0)].kind.clone()),
                None if self.globals.contains(name) => {
                    self.module_value(name).and_then(|at| self.world.values[at].kind.clone())
                }
                None => self.hints.get(&self.exprs[target].span.start).cloned(),
            },
            AstKind::Attribute(..) => self.target(target).ok().map(|place| self.of(place)),
            _ => None,
        };
        self.world.errors.truncate(before);
        found.filter(|kind| !kind.is_unknown())
    }

    pub(crate) fn value(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        self.expr(id)
    }

    pub(crate) fn name_of(&mut self, target: ast::ExprId) -> Checked<&'a Name> {
        let exprs = self.exprs;
        match &exprs[target].kind {
            AstKind::Name(name) => Ok(name),
            _ => self.unsupported("this target of an assignment", exprs[target].span),
        }
    }

    pub(crate) fn target(&mut self, target: ast::ExprId) -> Checked<ExprId> {
        let exprs = self.exprs;
        let span = exprs[target].span;
        match &exprs[target].kind {
            AstKind::Name(name) => self.named(name, span),
            AstKind::Attribute(of, name) => {
                let made = self.expr(*of)?;
                match self.field(made, name, span)? {
                    Some(place) => self.not_record(place, made),
                    None => {
                        let kind = self.of(made);
                        if kind.members().contains(&Type::None) {
                            return self.may_be_none(&format!("set `.{name}`"), made, span);
                        }
                        let text = format!("`{kind}` has no field `{name}`");
                        self.fail(Code::UnresolvedAttribute, span, text)
                    }
                }
            }
            _ => self.unsupported("this target of an assignment", span),
        }
    }

    pub(crate) fn set_to(
        &mut self,
        target: ast::ExprId,
        made: ExprId,
        written: ast::ExprId,
    ) -> Checked<Vec<StmtKind>> {
        self.set(target, &Given { made, written })
    }

    fn set(&mut self, target: ast::ExprId, given: &Given) -> Checked<Vec<StmtKind>> {
        let exprs = self.exprs;
        match &exprs[target].kind {
            AstKind::Tuple(all) | AstKind::List(all) => self.spread(all, given),
            AstKind::Name(name) if !self.globals.contains(name) => self.set_local(name, target, given),
            AstKind::Subscript(of, at) => self.set_item(target, (*of, *at), given),
            _ => {
                if let Some(sent) = self.set_property(target, given)? {
                    return Ok(sent);
                }
                let place = self.target(target)?;
                self.changeable(place)?;
                let wanted = self.of(place);
                let shown = self.world.text(self.scope.unit, target).into();
                let made = self.fits(&shown, &wanted, given)?;
                self.now_holds(place, made);
                Ok(vec![StmtKind::Store(place, made)])
            }
        }
    }

    pub(crate) fn now_holds(&mut self, place: ExprId, made: ExprId) {
        self.changed(place);
        let mut of = made;
        while let ExprKind::Into(inner) = self.tree[of].kind {
            of = inner;
        }
        let (got, wanted) = (self.of(of), self.of(place));
        if let (Some(spot), Type::Union(_)) = (self.spot(place), &wanted)
            && got != wanted
            && got != Type::Never
        {
            let seen = wanted.without(|one| !self.world.fits(one, &got) && !self.world.fits(&got, one));
            self.narrowed.insert(spot, seen);
        }
    }

    fn set_local(&mut self, name: &Name, target: ast::ExprId, given: &Given) -> Checked<Vec<StmtKind>> {
        let got = self.of(given.made);
        let (local, made) = match self.names.get(name) {
            Some(local) => {
                let local = *local;
                let wanted = self.locals[large(local.0)].kind.clone();
                self.widened_later(local, &wanted, &got)?;
                self.borrows_later(local, &wanted, given.made)?;
                (local, self.fits(name, &wanted, given)?)
            }
            None => {
                let hint = self.hints.get(&self.exprs[target].span.start).cloned();
                let kind = hint.filter(|hint| self.world.fits(&got, hint)).unwrap_or(got);
                let (kind, made) = match self.held_as_lent(given.made) {
                    Some((lent, raw)) => (lent, raw),
                    None => (kind.clone(), self.fitted(given.made, &kind).ok_or(Failed)?),
                };
                (self.bind(name, kind, target), made)
            }
        };
        let place = self.add(
            ExprKind::Local(local),
            self.locals[large(local.0)].kind.clone(),
            self.exprs[target].span,
        );
        self.now_holds(place, made);
        if self.modes.get(large(local.0)) == Some(&types::Mode::Change) {
            self.replaced_whole(name, &self.of(place), self.exprs[target].span)?;
            return Ok(vec![StmtKind::Store(place, made)]);
        }
        Ok(vec![self.kept_in(local, made)])
    }

    fn replaced_whole(&mut self, name: &Name, of: &Type, span: Span) -> Checked<()> {
        if !of.class().is_some_and(|class| self.world.classes[class].is_open) {
            return Ok(());
        }
        let text = format!(
            "inout `{name}` may be a subclass object the caller passed as `{of}`, so it changes field by field \
             and is not replaced whole"
        );
        let fix = Fix::help(format!("assign the fields of `{name}`"));
        self.fail_with(Code::InvalidAssignment, span, text, fix)
    }

    fn set_item(
        &mut self,
        target: ast::ExprId,
        (of, at): (ast::ExprId, ast::ExprId),
        given: &Given,
    ) -> Checked<Vec<StmtKind>> {
        let made = self.expr(of)?;
        let span = self.exprs[of].span;
        if let AstKind::Slice(ends) = &self.exprs[at].kind {
            return self.set_slice(made, ends, (given.made, given.written), span);
        }
        let kind = self.of(made);
        if self.is_open_type(&kind) && self.learn_by_method(made, "__setitem__", &[at, given.written]) {
            return Err(Failed);
        }
        let func = kind.class().and_then(|class| self.world.method(class, "__setitem__"));
        let Some(func) = func else {
            return self.no_item_set(&kind, self.exprs[target].span, span);
        };
        self.changeable(made)?;
        self.takes_no_items(made, ("__setitem__", types::Mode::Change))?;
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let [_, key, item] = params.as_slice() else {
            return Err(Failed);
        };
        let shown = self.world.text(self.scope.unit, of).into();
        let index = self.expected(at, Some(&key.kind))?;
        let index = self.fits(&shown, &key.kind, &Given { made: index, written: at })?;
        let mut value = self.fits(&shown, &item.kind, given)?;
        let mut out = Vec::new();
        if self.runs(at) || self.runs(given.written) && !matches!(self.tree[index].kind, ExprKind::Literal(_))
        {
            value = self.made_first(value, &mut out);
        }
        out.push(StmtKind::Expr(self.send(func, made, vec![index, value], span)?));
        Ok(out)
    }

    pub(crate) fn runs(&self, id: ast::ExprId) -> bool {
        let mut runs = false;
        crate::flow::walk(self.exprs, id, &mut |id| {
            runs |= matches!(self.exprs[id].kind, AstKind::Call(_) | AstKind::Named(..));
        });
        runs
    }

    pub(crate) fn kept_in(&mut self, local: LocalId, made: ExprId) -> StmtKind {
        if self.lends(made) && !self.world.classes.is_shared(&self.tree[made].of) {
            self.locals[large(local.0)].hold = Hold::Ref;
        }
        if self.is_borrowed(local) {
            self.origins.entry(local).or_insert(made);
        }
        if self.is_borrowed(local) { StmtKind::Refer(local, made) } else { StmtKind::Set(local, made) }
    }

    pub(crate) fn lends(&self, made: ExprId) -> bool {
        match &self.tree[made].kind {
            ExprKind::Field(..) | ExprKind::Global(_) => true,
            ExprKind::Local(local) => {
                self.is_borrowed(*local) || !self.locals[large(local.0)].name.is_empty()
            }
            ExprKind::Member(of) => self.lends(*of),
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => self.world.func(*func).lends,
            ExprKind::Choice(_, then, other) => self.lends(*then) || self.lends(*other),
            ExprKind::Block(_, value) | ExprKind::Set(_, _, value) => self.lends(*value),
            _ => false,
        }
    }

    fn borrows_later(&mut self, local: LocalId, wanted: &Type, made: ExprId) -> Checked<()> {
        if matches!(wanted, Type::Lent(_)) || !self.world.fits(&self.of(made), wanted) {
            return Ok(());
        }
        let lent = self.joined_sides([made, made], wanted.clone());
        let at = self.locals[large(local.0)].span;
        if lent != *wanted && self.learn(at, lent) { Err(Failed) } else { Ok(()) }
    }

    fn widened_later(&mut self, local: LocalId, wanted: &Type, got: &Type) -> Checked<()> {
        let at = self.locals[large(local.0)].span;
        let holds_none = wanted.members().contains(&Type::None) || got.members().contains(&Type::None);
        let is_written = self.written.contains(&local);
        if !holds_none || is_written || self.world.fits(got, wanted) || wanted.is_unknown() {
            return Ok(());
        }
        let both = Type::union([wanted.clone(), got.clone()]);
        if self.learn(at, both) { Err(Failed) } else { Ok(()) }
    }

    fn spread(&mut self, targets: &[ast::ExprId], given: &Given) -> Checked<Vec<StmtKind>> {
        let of = self.of(given.made);
        let span = self.exprs[given.written].span;
        let has_star = targets.iter().any(|id| matches!(self.exprs[*id].kind, AstKind::Star(_)));
        let sides = self.world.sides_of(&of).filter(|all| all.len() == targets.len() && !has_star);
        let Some(all) = sides else {
            return self.taken_apart(targets, given.made, given.written);
        };
        let mut out = Vec::new();
        let mut parts = Vec::new();
        let made = match &self.tree[given.made].kind {
            ExprKind::Make(made) if matches!(of, Type::Tuple(_)) => made.clone(),
            _ => Vec::new(),
        };
        if made.is_empty() {
            let (local, read) = self.kept(given.made);
            out.push(self.kept_in(local, given.made));
            parts = self.fields_of(read, &all, span);
        }
        for one in made {
            let one = match self.tree[one].kind {
                ExprKind::Into(inner) => inner,
                _ => one,
            };
            let (local, read) = self.kept(one);
            out.push(self.kept_in(local, one));
            parts.push(read);
        }
        for (target, made) in targets.iter().zip(parts) {
            out.extend(self.set(*target, &Given { made, written: given.written })?);
        }
        Ok(out)
    }

    pub(crate) fn bind(&mut self, name: &Name, kind: Type, target: ast::ExprId) -> LocalId {
        let local = self.local(name, kind, self.exprs[target].span);
        self.names.insert(name.clone(), local);
        local
    }

    pub(crate) fn fits(&mut self, name: &Name, wanted: &Type, given: &Given) -> Checked<ExprId> {
        if let Some(made) = self.fitted(given.made, wanted) {
            return Ok(made);
        }
        let got = self.of(given.made);
        if wanted.is_unknown() {
            return Err(Failed);
        }
        let fix = match (wanted, &got) {
            (Type::Int, Type::Float) => self.started_as_float(name),
            (Type::Float, Type::Int) => as_float(self.world, self.scope.unit, given.written),
            _ => self.renamed(name, &got, given.written),
        };
        let span = self.exprs[given.written].span;
        let text = format!("cannot assign {got} to `{name}` of type {wanted}");
        match fix {
            Some(fix) => self.fail_with(Code::InvalidAssignment, span, text, fix),
            None => self.fail(Code::InvalidAssignment, span, text),
        }
    }

    fn renamed(&self, name: &Name, got: &Type, written: ast::ExprId) -> Option<Fix> {
        let from = self.exprs[written].span.start;
        let at =
            self.body.iter().position(|s| matches!(s.kind, Ast::Assign(_, value) if value == written))?;
        let stmt = &self.body[at];
        let new = format!("{name}_{got}");
        let mut spans = Vec::new();
        let mut taken = false;
        each_expr(self.exprs, &self.body[at..], &mut |id| {
            let expr = &self.exprs[id];
            if let AstKind::Name(n) = &expr.kind {
                taken |= **n == *new;
                if n == name {
                    spans.push(expr.span);
                }
            }
        });
        let own_value = spans.iter().any(|s| s.start >= from && s.end <= stmt.span.end);
        if taken || own_value || self.names.contains_key(new.as_str()) {
            return None;
        }
        let edits = spans.into_iter().map(|span| Edit { span, text: new.clone() }).collect();
        Some(Fix::safe(format!("a variable keeps one type; name the new value `{new}`"), edits))
    }

    fn started_as_float(&self, name: &Name) -> Option<Fix> {
        let mut start = None;
        for stmt in self.body {
            if let Ast::Assign(targets, value) = &stmt.kind
                && let [target] = targets.as_slice()
                && matches!(&self.exprs[*target].kind, AstKind::Name(n) if n == name)
            {
                start = start.or(Some(*value));
            }
        }
        let mut fix = as_float(self.world, self.scope.unit, start?)?;
        fix.message = fix.message.replace("make it a float", "start it as a float");
        fix.applies = Applies::Unsafe;
        Some(fix)
    }

    fn declare(
        &mut self,
        target: ast::ExprId,
        kind: Type,
        value: Option<ast::ExprId>,
    ) -> Checked<Vec<StmtKind>> {
        let name = self.name_of(target)?;
        if self.names.contains_key(name) || self.globals.contains(name) {
            let text = format!("`{name}` already has a type");
            let fix = Fix::help("write the type where the variable is first assigned");
            return self.fail_with(Code::InvalidAssignment, self.exprs[target].span, text, fix);
        }
        let made = value.map(|id| self.expected(id, Some(&kind)).map(|made| (id, made))).transpose();
        let kind = match &made {
            Ok(Some((_, made))) => {
                let hint = self.hints.get(&self.exprs[target].span.start);
                let kind = hint.filter(|hint| **hint == self.world.lented(&kind)).cloned().unwrap_or(kind);
                self.kind_held(*made, kind)
            }
            _ => kind,
        };
        let local = self.bind(name, kind.clone(), target);
        self.written.insert(local);
        let Some((written, made)) = made? else {
            return Ok(Vec::new());
        };
        if let Some(made) = self.fitted(made, &kind) {
            let place = self.add(ExprKind::Local(local), kind, self.exprs[target].span);
            self.now_holds(place, made);
            return Ok(vec![self.kept_in(local, made)]);
        }
        let got = self.of(made);
        let text = format!("cannot assign {got} to `{name}` of type {kind}");
        let other = Fix::help(format!("annotate `{name}: {got}`, or give it a value of type {kind}"));
        let as_float =
            if kind == Type::Float { as_float(self.world, self.scope.unit, written) } else { None };
        self.fail_with(Code::InvalidAssignment, self.exprs[written].span, text, as_float.unwrap_or(other))
    }

    fn augmented(
        &mut self,
        to: ast::ExprId,
        op: Binary,
        by: ast::ExprId,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        if let AstKind::Subscript(of, at) = self.exprs[to].kind {
            return self.item_changed((of, at), op, by, span);
        }
        if let Some(out) = self.property_changed((to, op, by), span)? {
            return Ok(out);
        }
        let place = self.target(to)?;
        self.changeable(place)?;
        let (place, mut out) = self.steady(place, span);
        let read = self.read(place);
        let of = self.of(read);
        let is_copied = self.runs(by) && of.is_register();
        let left = if is_copied { self.add(ExprKind::Copy(read), of, span) } else { read };
        let Some(made) = self.updated(op, (left, by), &mut out, span)? else {
            return Ok(out);
        };
        let (wanted, got) = (self.of(left), self.of(made));
        if wanted != got {
            let text = format!("this would change the type from {wanted} to {got}");
            let started = match &self.exprs[to].kind {
                AstKind::Name(name) => self.started_as_float(name),
                _ => None,
            };
            let fix = started.unwrap_or(Fix::help("give the new value a name of its own"));
            return self.fail_with(Code::InvalidAssignment, span, text, fix);
        }
        let held = self.of(place);
        let made = self.fitted(made, &held).ok_or(Failed)?;
        self.now_holds(place, made);
        out.push(StmtKind::Store(place, made));
        Ok(out)
    }
}
