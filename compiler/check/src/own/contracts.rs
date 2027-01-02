use std::collections::BTreeSet;
use types::syntax::Name;
use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::{ClassId, ExprId, ExprKind, FuncId, Hold, LocalId, Mode, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::has;
use declare::func::lent::inside;
use declare::func::owning::INOUT;

impl FnCx<'_, '_> {
    pub(crate) fn changes_by(&mut self, own: ExprId, name: &str, span: Span) -> Checked<()> {
        let params = self.method_of(own, name).and_then(|func| self.world.func(func).params.as_ref());
        let mode = params.and_then(|params| params.first()).map(|own| own.mode);
        if mode == Some(Mode::Read) { Ok(()) } else { self.changes_from(own, span) }
    }

    pub(crate) fn changeable(&mut self, place: ExprId) -> Checked<()> {
        self.changes_from(place, self.tree[place].span)
    }

    pub(crate) fn changes_from(&mut self, place: ExprId, span: Span) -> Checked<()> {
        let (mut left, mut seen) = (vec![(place, span)], BTreeSet::new());
        while let Some((at, span)) = left.pop() {
            match self.tree[at].kind {
                ExprKind::Member(of) if matches!(self.tree[of].of, Type::Lent(_)) => {
                    return self.changes_lent(of, span);
                }
                ExprKind::Local(local) if !seen.insert(local) => continue,
                ExprKind::Local(local) if !self.origins.contains_key(&local) => {
                    self.changes_local(local, span)?;
                }
                _ => self.changes_step(at, span, seen.is_empty())?,
            }
            left.extend(self.given_from(at, span));
        }
        Ok(())
    }

    fn changes_step(&mut self, at: ExprId, span: Span, is_direct: bool) -> Checked<()> {
        match self.tree[at].kind {
            ExprKind::Field(of, _) => {
                self.not_frozen(at, of)?;
                self.not_shared(at, of)
            }
            ExprKind::Global(value) => self.changes_value(value, span),
            ExprKind::Call(func, _) if is_direct => self.not_default(at, func),
            _ => Ok(()),
        }
    }

    fn not_default(&mut self, made: ExprId, func: FuncId) -> Checked<()> {
        let is_default = matches!(&self.of(made), Type::To(of) if !matches!(**of, Type::Union(_)));
        if !is_default || &*self.world.func(func).name != "get__2" {
            return Ok(());
        }
        let text = "a change through `get` with a default reaches the stored value only when the key exists";
        let help =
            "use `setdefault(k, default)`, which stores the default, or bind the result to a name first";
        self.fail_with(Code::InvalidInout, self.tree[made].span, text, Fix::help(help))
    }

    fn given_from(&mut self, at: ExprId, span: Span) -> Vec<(ExprId, Span)> {
        if let Some(own) = self.any_changes(at) {
            return vec![(own, span)];
        }
        match self.tree[at].kind {
            ExprKind::Field(of, _) | ExprKind::Member(of) | ExprKind::Block(_, of) => vec![(of, span)],
            ExprKind::Choice(_, then, other) => vec![(then, span), (other, span)],
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => {
                let is_own = self.world.func(func).scope.in_program();
                let owners = self.owners_of(at).into_iter();
                owners.map(|one| (one, if is_own { self.tree[one].span } else { span })).collect()
            }
            ExprKind::Local(local) => {
                let Some(from) = self.origins.get(&local).cloned() else {
                    return Vec::new();
                };
                self.changed.entry(local).or_insert(span);
                let bound = self.bound_at(local, span);
                from.into_iter().map(|one| (one, self.given_at(one, bound))).collect()
            }
            _ => Vec::new(),
        }
    }

    fn bound_at(&self, local: LocalId, span: Span) -> Span {
        let held = &self.locals[large(local.0)];
        if held.name.is_empty() || !self.scope.in_program() {
            return span;
        }
        self.looped_over(span).unwrap_or(held.span)
    }

    fn given_at(&self, one: ExprId, bound: Span) -> Span {
        if matches!(self.tree[one].kind, ExprKind::Global(_)) { self.tree[one].span } else { bound }
    }

    fn owners_of(&self, made: ExprId) -> Vec<ExprId> {
        let (ExprKind::Call(func, args) | ExprKind::Virtual(func, args)) = &self.tree[made].kind else {
            return Vec::new();
        };
        let part = self.of(made);
        let lends = self.world.func(*func).lends || matches!(part, Type::To(_));
        if !self.scope.in_program() || !lends {
            return Vec::new();
        }
        let classes = &self.world.classes;
        let holds =
            |arg: &ExprId| inside(&part).members().iter().any(|one| classes.may_hold(&self.of(*arg), one));
        args.iter().copied().filter(holds).collect()
    }

    pub(crate) fn is_lent_function(&self, made: ExprId) -> bool {
        let expr = &self.tree[made];
        self.world.classes.is_closure(&expr.of)
            && matches!(expr.kind, ExprKind::Local(local) if self.modes.get(large(local.0)) == Some(&Mode::Read) || self.is_borrowed(local))
    }

    fn takes_share(&self, local: LocalId, made: ExprId) -> bool {
        self.world.classes.is_shared(&self.of(made))
            && !self.is_lent_function(made)
            && !(self.holds_count(made) && self.only_calls(local) && self.is_lasting(made))
    }

    pub(crate) fn kept_in(&mut self, local: LocalId, made: ExprId) -> Checked<StmtKind> {
        if self.lends(made) && !self.takes_share(local, made) {
            self.locals[large(local.0)].hold = Hold::Ref;
        }
        let is_pointer = matches!(self.locals[large(local.0)].kind, Type::To(_));
        if self.is_borrowed(local) || is_pointer {
            self.origins.entry(local).or_default().push(made);
            if let Some(span) = self.changed.get(&local).copied() {
                self.changes_from(made, span)?;
            }
        }
        if self.is_borrowed(local) {
            return Ok(StmtKind::Refer(local, made));
        }
        Ok(StmtKind::Set(local, made))
    }

    fn changes_value(&mut self, at: usize, span: Span) -> Checked<()> {
        let name = self.world.value_name(at);
        let func = self.world.func(self.id);
        if self.globals.contains(&name) || !func.scope.in_program() || func.decl.is_none() {
            return Ok(());
        }
        let all = func.span;
        let is_told = |(one, known): &(Span, Name)| {
            *known == name
                && one.file == all.file
                && *one != span
                && all.start <= one.start
                && one.end <= all.end
        };
        if self.world.undeclared.iter().any(is_told) || self.world.is_declared_around(span, &name) {
            return Ok(());
        }
        let text = format!("`{}` changes the module value `{name}`", func.name);
        self.world.undeclared.push((span, name));
        self.fail(Code::ReadonlyGlobal, span, text)
    }

    fn not_frozen(&mut self, place: ExprId, of: ExprId) -> Checked<()> {
        let seen = self.of(of);
        let frozen = seen.class().and_then(|class| self.world.frozen_below(class));
        match self.data_of(frozen.as_ref().unwrap_or(&seen)) {
            Some((data, class)) if data.is_frozen && !data.is_record && !self.is_own_field(place, &seen) => {
                let span = self.tree[place].span;
                let shown = self.world.input.sources.text(span);
                let text = format!("cannot change `{shown}`: `{class}` is a frozen dataclass");
                let fix = Fix::help(format!("build a new `{class}` with the changed value"));
                self.fail_with(Code::InvalidAssignment, span, text, fix)
            }
            _ => Ok(()),
        }
    }

    fn is_own_field(&self, place: ExprId, of: &Type) -> bool {
        let (Some(class), ExprKind::Field(_, at)) = (of.class(), &self.tree[place].kind) else {
            return false;
        };
        let Some(field) = self.world.classes[class].fields.get(*at) else { return false };
        let lineage = self.world.lineage(self.world.infos[large(class.0)].decl);
        let is_data = |decl: &usize| {
            let decl = &self.world.class_decls[*decl];
            has(&self.world.units[decl.unit].module.exprs, &decl.decl.decorators, "dataclass")
        };
        let base = lineage.iter().copied().find(is_data).filter(|base| lineage.first() != Some(base));
        let above = base.and_then(|base| {
            (0..self.world.infos.len()).find(|at| {
                let id = ClassId(small(*at));
                self.world.infos[*at].decl == base && self.world.classes.is_below(class, id)
            })
        });
        above.is_some_and(|above| {
            self.world.classes.0[above].fields.iter().all(|known| known.name != field.name)
        })
    }

    fn holds_count(&self, of: ExprId) -> bool {
        matches!(self.of(of), Type::Class(class, _) if self.world.classes[class].counts.is_some())
    }

    fn not_shared(&mut self, place: ExprId, of: ExprId) -> Checked<()> {
        let is_free = self.world.classes.is_shared(&self.of(place)) || !self.scope.in_program();
        if is_free || !self.holds_count(of) {
            return Ok(());
        }
        let span = self.tree[place].span;
        let (shown, class) = (self.world.input.sources.text(span).to_owned(), self.of(of));
        let text =
            format!("cannot change `{shown}`: a `{class}` may have several names, which share its fields");
        let fix = Fix::help("work out the value before the exception is made, and pass it in".to_owned());
        self.fail_with(Code::InvalidAssignment, span, text, fix)
    }

    pub(crate) fn counted_part(&mut self, place: ExprId) -> ExprId {
        let ExprKind::Field(of, _) = self.tree[place].kind else {
            return place;
        };
        let (kind, span) = (self.of(place), self.tree[place].span);
        let classes = &self.world.classes;
        let is_copied = classes.is_shared(&kind) && classes.needs_drop(&kind) && self.scope.in_program();
        if is_copied && self.holds_count(of) { self.add(ExprKind::Copy(place), kind, span) } else { place }
    }

    fn changes_local(&mut self, local: LocalId, span: Span) -> Checked<()> {
        let is_read = self.modes.get(large(local.0)) == Some(&Mode::Read);
        if !is_read {
            return Ok(());
        }
        let name = self.locals[large(local.0)].name.clone();
        if self.world.classes.is_shared(&self.locals[large(local.0)].kind) && !self.is_any_read(local) {
            return Ok(());
        }
        if self.changes_captured(large(local.0)) {
            return Err(Failed);
        }
        let text = format!("cannot change read-only parameter `{name}`");
        match self.declared_as(&name, INOUT) {
            Some(fix) => self.fail_with(Code::ReadonlyParameter, span, text, fix),
            None => Err(Failed),
        }
    }

    pub(super) fn declared_as(&self, name: &Name, how: &str) -> Option<Fix> {
        self.world.contract(self.id, name, how)
    }
}
