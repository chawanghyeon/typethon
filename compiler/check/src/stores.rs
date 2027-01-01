use types::syntax::diagnostics::{Applies, Code, Fix, Span, large};
use types::syntax::{self as ast, Binary, ExprKind as AstKind, Name, StmtKind as Ast};
use types::{ExprId, ExprKind, LocalId, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::kinds::{annotated, iterator};
use declare::signatures::as_float;

pub(crate) struct Given {
    pub(crate) made: ExprId,
    pub(crate) written: ast::ExprId,
    pub(crate) at: Option<Span>,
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
                    Some(kind) => {
                        self.iterates = *value;
                        kind?
                    }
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
        self.set(target, &Given { made, written, at: None })
    }

    fn is_parts(&self, target: ast::ExprId) -> bool {
        matches!(self.exprs[target].kind, AstKind::Tuple(_) | AstKind::List(_))
    }

    pub(crate) fn no_changed_object(&mut self, id: ast::ExprId, call: &ast::Call) -> Checked<()> {
        let AstKind::Attribute(of, name) = &self.exprs[call.callee].kind else {
            return Ok(());
        };
        if self.alone == Some(id) || !self.scope.in_program() || !declare::method_rules::is_update(name) {
            return Ok(());
        }
        let own = self.world.text(self.scope.unit, *of);
        let text = format!("`{name}` gives back the object it changed, which has one owner");
        let help = Fix::help(format!("call it in a statement of its own, and go on with `{own}`"));
        self.fail_with(Code::InvalidCall, self.exprs[id].span, text, help)
    }

    fn assign(&mut self, targets: &[ast::ExprId], value: ast::ExprId, span: Span) -> Checked<Vec<StmtKind>> {
        let wanted = targets.first().and_then(|target| self.wanted_in(*target, value));
        self.iterates = matches!(self.exprs[value].kind, AstKind::Call(_)).then_some(value);
        if let Some(done) = self.exchanged(targets, value, span)? {
            return Ok(done);
        }
        if let Some(done) = self.told_columns(targets, value, span)? {
            return Ok(done);
        }
        if let [target] = targets
            && let Some(done) = self.trimmed((*target, value), wanted.as_ref(), span)?
        {
            return Ok(done);
        }
        self.unpacks = self.awaited_parts(targets, value);
        let before = self.world.errors.len();
        let made = self.made_for(targets, (value, wanted.as_ref()));
        if made.is_err() {
            self.told_by_side(targets, value);
            self.renamed_items(targets, value, before);
        }
        let made = self.given_value(targets, value, made?)?;
        if let [target] = targets {
            return self.set(*target, &Given { made, written: value, at: None });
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
            out.extend(self.set(*target, &Given { made, written: value, at: None })?);
        }
        Ok(out)
    }

    fn awaited_parts(&self, targets: &[ast::ExprId], value: ast::ExprId) -> Option<Span> {
        let AstKind::Await(of) = self.exprs[value].kind else {
            return None;
        };
        matches!(targets, [target] if self.is_parts(*target)).then(|| self.exprs[of].span)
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
            AstKind::Attribute(..) => self.target(target).ok().map(|place| self.slot(place)),
            AstKind::Subscript(of, key) => self.key_wanted(*of, *key),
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
                if let Some(class) = exprs[*of].name().and_then(|own| self.own_class(own)) {
                    return self.set_through_class(class, name, span);
                }
                if let Some(class) = exprs[*of].name().filter(|own| !self.is_variable(own)) {
                    self.not_through_subclass(class, name, span)?;
                }
                let made = self.expr(*of)?;
                match self.field(made, name, span)? {
                    Some(place) => self.not_record(place, made),
                    None => {
                        let kind = self.of(made);
                        if kind.members().contains(&Type::None) {
                            return self.may_be_none(&format!("set `.{name}`"), made, span);
                        }
                        self.no_field_set(&kind, name, span)
                    }
                }
            }
            _ => self.unsupported("this target of an assignment", span),
        }
    }

    pub(crate) fn set(&mut self, target: ast::ExprId, given: &Given) -> Checked<Vec<StmtKind>> {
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
                let shown = self.world.text(self.scope.unit, target).into();
                self.put_in(place, &shown, given)
            }
        }
    }

    pub(crate) fn put_in(&mut self, place: ExprId, shown: &Name, given: &Given) -> Checked<Vec<StmtKind>> {
        self.changeable(place)?;
        let wanted = self.slot(place);
        let as_float = self.field_as_float(place).filter(|_| wanted == Type::Int);
        if let Some(fix) = as_float.filter(|_| self.of(given.made) == Type::Float) {
            let text = format!("cannot assign float to `{shown}` of type int");
            return self.fail_with(Code::InvalidAssignment, self.exprs[given.written].span, text, fix);
        }
        let made = self.fits(shown, &wanted, given)?;
        self.now_holds(place, made);
        Ok(vec![StmtKind::Store(place, made)])
    }

    pub(crate) fn now_holds(&mut self, place: ExprId, made: ExprId) {
        self.changed(place);
        let mut of = made;
        while let ExprKind::Into(inner) = self.tree[of].kind {
            of = inner;
        }
        let wanted = declare::lent::inside(&self.of(place)).clone();
        let got = if self.world.erased(&wanted) == wanted { self.of(of) } else { self.told_of(of) };
        if let (Some(spot), Type::Union(_)) = (self.spot(place), &wanted)
            && got != wanted
            && got != Type::Never
        {
            let seen = wanted.without(|one| !self.world.fits(one, &got) && !self.world.fits(&got, one));
            self.put.insert(spot.clone());
            self.narrowed.insert(spot, seen);
        }
    }

    fn set_local(&mut self, name: &Name, target: ast::ExprId, given: &Given) -> Checked<Vec<StmtKind>> {
        let got = self.slot(given.made);
        let is_apart = |local: &LocalId| {
            let wanted = &self.locals[large(local.0)].kind;
            self.unread.contains(name) && !wanted.is_unknown() && !self.world.fits(&got, wanted)
        };
        let known = self.names.get(name).copied().filter(|local| !is_apart(local));
        let (local, made) = match known {
            Some(local) => {
                let wanted = self.locals[large(local.0)].kind.clone();
                self.widened_later(local, &wanted, &got)?;
                self.borrows_later(local, &wanted, given.made)?;
                let made = self.fits_local(name, (&wanted, target), given)?;
                if self.reassigned(name, local, target).is_err() {
                    self.modes[large(local.0)] = types::Mode::Keep;
                }
                (local, made)
            }
            None => {
                let hint = self.hints.get(&self.exprs[target].span.start).cloned();
                if let Some(hint) = &hint
                    && self.is_open_type(&got)
                    && self.learn_from(given.made, hint)
                {
                    return Err(Failed);
                }
                let kind = hint.filter(|hint| self.world.fits(&got, hint)).unwrap_or(got);
                let (kind, made) = match self.held_as_lent(given.made) {
                    Some((lent, raw)) => (lent, raw),
                    None => (kind.clone(), self.fitted(given.made, &kind).ok_or(Failed)?),
                };
                (self.bind(name, kind, target), made)
            }
        };
        let kind = self.locals[large(local.0)].kind.clone();
        let held = kind.lent().map_or(made, |_| given.made);
        let place = self.add(ExprKind::Local(local), kind, self.exprs[target].span);
        self.now_holds(place, held);
        if self.modes.get(large(local.0)) == Some(&types::Mode::Change) {
            self.replaced_whole(name, &self.of(place), self.exprs[target].span)?;
            return Ok(vec![StmtKind::Store(place, made)]);
        }
        Ok(vec![self.kept_in(local, made)?])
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
        if let Some(out) = self.key_set(made, (target, at), given)? {
            return Ok(out);
        }
        let kind = self.of(made);
        if self.is_open_type(&kind) && self.learn_by_method(made, "__setitem__", &[at, given.written]) {
            return Err(Failed);
        }
        let func = kind.class().and_then(|class| self.world.method(class, "__setitem__"));
        let Some(func) = func else {
            return self.no_item_set(&kind, self.exprs[target].span, span);
        };
        self.changes_from(made, self.exprs[target].span)?;
        self.takes_no_items(made, ("__setitem__", types::Mode::Change))?;
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let [_, key, item] = params.as_slice() else {
            return Err(Failed);
        };
        self.widens(&item.kind, made, given.made)?;
        let shown = self.world.text(self.scope.unit, of).into();
        let index = self.expected(at, Some(&key.kind))?;
        let index = self.fits(&shown, &key.kind, &Given { made: index, written: at, at: None })?;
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
        declare::flow::walk(self.exprs, id, &mut |id| {
            runs |= matches!(self.exprs[id].kind, AstKind::Call(_) | AstKind::Named(..));
        });
        runs
    }

    fn spread(&mut self, targets: &[ast::ExprId], given: &Given) -> Checked<Vec<StmtKind>> {
        let of = self.of(given.made);
        let is_star = |id: &ast::ExprId| matches!(self.exprs[*id].kind, AstKind::Star(_));
        let sides = self.world.sides_of(&of).filter(|all| all.len() == targets.len());
        let Some(all) = sides.filter(|_| !targets.iter().any(is_star)) else {
            return self.taken_apart(targets, given.made, given.written);
        };
        let (mut out, parts) = self.pulled(targets, given.made, &all)?;
        for (number, (target, made)) in targets.iter().zip(parts).enumerate() {
            let (written, at) = match &self.exprs[given.written].kind {
                AstKind::Tuple(all) if all.len() == targets.len() => (all[number], None),
                _ => (given.written, Some(self.exprs[*target].span)),
            };
            out.extend(self.set(*target, &Given { made, written, at })?);
        }
        Ok(out)
    }

    pub(crate) fn bind(&mut self, name: &Name, kind: Type, target: ast::ExprId) -> LocalId {
        let local = self.local(name, kind, self.exprs[target].span);
        self.names.insert(name.clone(), local);
        local
    }

    fn fits_local(
        &mut self,
        name: &Name,
        (wanted, target): (&Type, ast::ExprId),
        given: &Given,
    ) -> Checked<ExprId> {
        let before = self.world.errors.len();
        let seen = self.of(given.made);
        if self.world.classes.borrows(&seen) && self.world.unlent(&seen) == *wanted {
            return self.cannot_share(name, target);
        }
        let made = self.fits(name, wanted, given);
        let got = self.of(given.made);
        if self.world.errors[before..].last().is_some_and(|error| error.fix.is_none()) {
            let fix = self.named_by_type(self.exprs[target].span, &got);
            self.world.errors[before..].iter_mut().for_each(|error| error.fix = Some(fix.clone()));
        }
        if made.is_err() {
            self.bind(name, Type::Unknown, target);
        }
        made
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
            (Type::Float, Type::Int) if given.at.is_none() => {
                as_float(self.world, self.scope.unit, given.written)
            }
            _ => None,
        };
        let span = given.at.unwrap_or(self.exprs[given.written].span);
        if let Some(failed) = self.not_a_part(&self.told_of(given.made), wanted, span) {
            return Err(failed);
        }
        let text = format!("cannot assign {got} to `{name}` of type {wanted}");
        match fix {
            Some(fix) => self.fail_with(Code::InvalidAssignment, span, text, fix),
            None => self.fail(Code::InvalidAssignment, span, text),
        }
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
                let kind = hint.filter(|hint| **hint == self.world.pointed(&kind)).cloned().unwrap_or(kind);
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
            return Ok(vec![self.kept_in(local, made)?]);
        }
        let got = self.of(made);
        if let Some(failed) = self.not_a_part(&self.told_of(made), &kind, self.exprs[written].span) {
            return Err(failed);
        }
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
            if let AstKind::Slice(_) = self.exprs[at].kind {
                return self.changed_slice(self.exprs[to].span);
            }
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
        let Some(made) = self.changed_by(op, (read, by), &mut out, span)? else {
            return Ok(out);
        };
        let (wanted, got) = (of, self.of(made));
        if wanted != got {
            let text = format!("this would change the type from {wanted} to {got}");
            let started = match &self.exprs[to].kind {
                AstKind::Name(name) => self.started_as_float(name),
                _ if got == Type::Float => self.field_as_float(place),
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
