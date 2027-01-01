use std::sync::Arc;

use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Name, StmtKind as Written};
use types::{ClassId, ExprId, ExprKind, FuncId, Hold, LocalId, Mode, ParamType, Type};

use crate::context::FnCx;
use crate::flow::each_stmt;
use crate::names::methods;
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) fn inside(of: &Type) -> &Type {
    of.lent().unwrap_or(of)
}

impl World<'_> {
    pub(crate) fn lented(&self, of: &Type) -> Type {
        if self.classes.is_shared(of) || self.classes.is_iterator(of) {
            return of.clone();
        }
        Type::Lent(Arc::new(of.clone()))
    }

    pub(crate) fn pointed(&self, of: &Type) -> Type {
        let of = inside(of);
        let all: Vec<&Type> = of.members().iter().filter(|one| **one != Type::None).collect();
        let is_one = matches!(all.as_slice(), [one] if one.lent().is_none() && self.lented(one) != **one);
        if is_one { Type::To(Arc::new(of.clone())) } else { self.lented(of) }
    }

    pub(crate) fn unlent_members(&self, of: &Type) -> Vec<Type> {
        inside(of).members().iter().map(|one| inside(one).clone()).collect()
    }

    pub(crate) fn unlent(&mut self, of: &Type) -> Type {
        if !self.classes.borrows(of) {
            return of.clone();
        }
        match of {
            Type::Lent(inner) | Type::To(inner) => self.unlent(inner),
            Type::Tuple(all) => Type::Tuple(all.iter().map(|one| self.unlent(one)).collect()),
            Type::Union(all) => Type::union(all.iter().map(|one| self.unlent(one)).collect::<Vec<_>>()),
            Type::Class(id, _) | Type::Bare(id, _) => {
                let info = &self.infos[large(id.0)];
                let (decl, args) = (info.decl, info.args.clone());
                let args = args.iter().map(|one| self.unlent(one)).collect();
                self.class_type(decl, args)
            }
            _ => of.clone(),
        }
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn lend(&mut self, made: ExprId) -> ExprId {
        let (of, span) = (self.of(made), self.tree[made].span);
        let lent = self.world.lented(&of);
        if of.lent().is_some() || lent == of {
            return made;
        }
        match self.tree[made].kind {
            ExprKind::Member(raw) if self.of(raw) == lent => raw,
            _ => self.tree.add(ExprKind::Lend(made), lent, span),
        }
    }

    pub(crate) fn point(&mut self, made: ExprId, wanted: &Type) -> ExprId {
        if self.of(made) == *wanted {
            return made;
        }
        let kind = match self.tree[made].kind.clone() {
            ExprKind::Member(raw) if self.of(raw) == *wanted => return raw,
            ExprKind::Into(inner) if self.is_split(inner) => return self.point(inner, wanted),
            ExprKind::Choice(test, then, other) => {
                ExprKind::Choice(test, self.point(then, wanted), self.point(other, wanted))
            }
            ExprKind::Block(stmts, value) => ExprKind::Block(stmts, self.point(value, wanted)),
            ExprKind::Set(local, value, then) => ExprKind::Set(local, value, self.point(then, wanted)),
            _ => ExprKind::Lend(made),
        };
        self.tree.add(kind, wanted.clone(), self.tree[made].span)
    }

    fn is_split(&self, made: ExprId) -> bool {
        matches!(self.tree[made].kind, ExprKind::Choice(..) | ExprKind::Block(..) | ExprKind::Set(..))
    }

    pub(crate) fn is_lent_place(&self, made: ExprId) -> bool {
        let expr = &self.tree[made];
        !self.world.classes.is_shared(&expr.of) && self.is_from_elsewhere(made)
    }

    fn is_from_caller(&self, local: LocalId) -> bool {
        let is_lent = matches!(self.modes.get(large(local.0)), Some(Mode::Read | Mode::Change));
        is_lent || self.is_borrowed(local)
    }

    fn is_from_elsewhere(&self, made: ExprId) -> bool {
        match &self.tree[made].kind {
            ExprKind::Global(_) => true,
            ExprKind::Local(local) => self.is_from_caller(*local),
            ExprKind::Member(of) => self.tree[*of].of.lent().is_some() || self.is_from_elsewhere(*of),
            ExprKind::Field(of, _) => self.is_from_elsewhere(*of),
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => self.world.func(*func).lends,
            ExprKind::Set(_, _, value) | ExprKind::Block(_, value) => self.is_from_elsewhere(*value),
            ExprKind::Choice(_, then, other) => {
                self.is_from_elsewhere(*then) || self.is_from_elsewhere(*other)
            }
            _ => false,
        }
    }

    pub(crate) fn lent_arg(&self, arg: &Type, column: &[ExprId]) -> Type {
        if column.iter().any(|made| self.is_lent_place(*made)) {
            return self.world.lented(arg);
        }
        let Type::Tuple(all) = arg else {
            return arg.clone();
        };
        let parts = |made: &ExprId| match &self.tree[*made].kind {
            ExprKind::Make(parts) if parts.len() == all.len() => Some(parts.clone()),
            _ => None,
        };
        let Some(rows) = column.iter().map(parts).collect::<Option<Vec<_>>>() else {
            return arg.clone();
        };
        let part = |(at, of): (usize, &Type)| {
            let column: Vec<ExprId> = rows.iter().map(|row| row[at]).collect();
            self.lent_arg(of, &column)
        };
        Type::Tuple(all.iter().enumerate().map(part).collect())
    }

    pub(crate) fn joined_sides(&self, sides: [ExprId; 2], joined: Type) -> Type {
        let is_turned = |side: &ExprId| self.is_lent_place(*side) && self.tree[*side].of != joined;
        if sides.iter().any(is_turned) { self.world.pointed(&joined) } else { joined }
    }

    pub(crate) fn turned_parts(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let (Type::Tuple(all), ExprKind::Make(parts)) = (wanted, &self.tree[made].kind) else {
            return None;
        };
        if parts.len() != all.len() {
            return None;
        }
        let (span, parts) = (self.tree[made].span, parts.clone());
        let parts: Option<Vec<ExprId>> =
            parts.into_iter().zip(all.iter()).map(|(part, of)| self.fitted(part, of)).collect();
        Some(self.add(ExprKind::Make(parts?), wanted.clone(), span))
    }

    pub(crate) fn kept_items(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let got = self.of(made);
        if !self.world.classes.borrows(&got) || self.world.classes.borrows(wanted) {
            return None;
        }
        let owned = self.world.unlent(&got);
        if !self.world.fits(&owned, wanted) {
            return None;
        }
        let span = self.tree[made].span;
        let shown = self.world.input.sources.text(span).to_owned();
        let part = match &self.tree[made].kind {
            ExprKind::Make(parts) => {
                parts.iter().find(|part| self.world.classes.borrows(&self.tree[**part].of)).copied()
            }
            _ => None,
        };
        let part = part.filter(|_| shown.starts_with(['[', '{', '(']));
        let span = part.map_or(span, |part| self.tree[part].span);
        if self.returning && matches!(got, Type::Union(_)) {
            return Some(self.add(ExprKind::Member(made), wanted.clone(), span));
        }
        let whole = |how: &str| self.world.copied().fix((&got, &shown), span, how);
        if self.returning {
            let name = &self.world.func(self.id).name;
            let text = format!("`{name}` returns a new list whose items it only borrows");
            let mut fix = self.copied_spread(span).unwrap_or_else(|| whole("return copies"));
            "return copies of the items".clone_into(&mut fix.message);
            let _: Checked<()> = self.fail_with(Code::MoveOutOfBorrow, span, text, fix);
            return Some(self.add(ExprKind::Member(made), wanted.clone(), span));
        }
        let text = match self.tree[made].kind {
            ExprKind::Local(_) => {
                format!("cannot move out of `{shown}`; its items belong to the lists it borrows from")
            }
            _ => "this new list only borrows its items, so it stays in the function that made it".to_owned(),
        };
        let fix = self.copied_spread(span).unwrap_or_else(|| whole("copy it"));
        let _: Checked<()> = self.fail_with(Code::MoveOutOfBorrow, span, text, fix);
        Some(self.add(ExprKind::Member(made), wanted.clone(), span))
    }

    pub(crate) fn kind_held(&mut self, made: ExprId, kind: Type) -> Type {
        let got = self.of(made);
        if self.world.classes.borrows(&got) && self.world.unlent(&got) == kind {
            return got;
        }
        match self.held_as_lent(made) {
            Some((of @ Type::To(_), _)) if *inside(&of) == kind => of,
            _ => self.joined_sides([made, made], kind),
        }
    }

    pub(crate) fn held_as_lent(&self, made: ExprId) -> Option<(Type, ExprId)> {
        let ExprKind::Member(raw) = self.tree[made].kind else {
            return None;
        };
        let of = &self.tree[raw].of;
        (matches!(of, Type::To(_)) || of.lent().is_some() && !self.lends(raw)).then(|| (of.clone(), raw))
    }

    pub(crate) fn pointed_raw(&self, made: ExprId) -> ExprId {
        match self.held_as_lent(made) {
            Some((Type::To(_), raw)) => raw,
            _ => made,
        }
    }

    fn lends_as(&mut self, got: &Type, wanted: &Type) -> bool {
        let borrows = self.world.classes.borrows(got) || self.world.classes.borrows(wanted);
        borrows
            && got != wanted
            && wanted.lent().is_none()
            && self.world.unlent(got) == self.world.unlent(wanted)
    }

    pub(crate) fn passed_as(&mut self, mut made: ExprId, param: &ParamType) -> Option<ExprId> {
        let (got, wanted) = (self.of(made), &param.kind);
        if self.changes_loosened(made, param) {
            return None;
        }
        if param.mode == Mode::Change {
            return self.whole_of(made, wanted).or_else(|| self.fitted(made, wanted));
        }
        if param.mode == Mode::Keep {
            return self.fitted(made, wanted);
        }
        if self.world.has_parts && self.world.fits_erased(&got, wanted) {
            return Some(made);
        }
        if self.lends_as(&got, wanted) {
            let span = self.tree[made].span;
            return Some(self.add(ExprKind::Member(made), wanted.clone(), span));
        }
        if got != *wanted && self.method_of_type(wanted, "displayed") {
            made = self.thawed(made).ok()?;
        }
        self.fitted(made, wanted)
    }

    fn whole_of(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let ExprKind::Member(whole) = self.tree[made].kind else {
            return None;
        };
        let (got, of) = (&self.tree[made].of, &self.tree[whole].of);
        if of == wanted {
            return Some(whole);
        }
        let Type::Union(wider) = of else { return None };
        let is_some = wanted.members().iter().all(|one| wider.contains(one));
        if got == wanted || !is_some || !matches!(wanted, Type::Union(_)) || !self.world.fits(got, wanted) {
            return None;
        }
        let span = self.tree[made].span;
        Some(self.add(ExprKind::Member(whole), wanted.clone(), span))
    }

    pub(crate) fn thawed(&mut self, made: ExprId) -> Checked<ExprId> {
        let span = self.tree[made].span;
        match self.method_of(made, methods::THAWED) {
            Some(thaw) => self.send(thaw, made, Vec::new(), span),
            None => Ok(made),
        }
    }

    fn method_of_type(&mut self, of: &Type, name: &str) -> bool {
        of.class().is_some_and(|class| self.world.find_method(class, name).is_some())
    }

    pub(crate) fn sharing(&mut self, func: FuncId, own: ExprId) -> (FuncId, ExprId) {
        self.shared_by(func, own).unwrap_or((func, own))
    }

    fn shared_by(&mut self, func: FuncId, own: ExprId) -> Option<(FuncId, ExprId)> {
        let known = self.world.func(func);
        let name = known.name.clone();
        let is_shares = !known.scope.in_program()
            && known.has(&self.world.units[known.scope.unit].module.exprs, "shares")
            && known.params.as_ref()?.first()?.mode == Mode::Read;
        if !is_shares {
            return None;
        }
        let info = &self.world.infos[large(self.of(own).class()?.0)];
        let (decl, args) = (info.decl, info.args.clone());
        let lent: Vec<Type> = args.iter().map(|of| self.world.lented(of)).collect();
        if lent == args {
            return None;
        }
        let kind = self.world.class_type(decl, lent);
        let func = self.world.method(kind.class()?, &name)?;
        let span = self.tree[own].span;
        let own = if self.is_new(own) {
            let lent = self.lend(own);
            let of = self.of(own);
            self.add(ExprKind::Member(lent), of, span)
        } else {
            own
        };
        Some((func, self.add(ExprKind::Member(own), kind, span)))
    }

    pub(crate) fn changes_lent(&mut self, made: ExprId, span: Span) -> Checked<()> {
        let shown = match self.owner_of(made) {
            Some(local) => self.locals[large(local.0)].name.to_string(),
            None => String::new(),
        };
        if let Some(from) = self.looped_over(span) {
            let of = self.world.input.sources.text(from);
            let text = format!("cannot change `{of}`; its items belong to the lists it borrows from");
            let fix = Fix::help("collect `copy.deepcopy` of each item into a list of its own");
            return self.fail_with(Code::BorrowedMutation, from, text, fix);
        }
        let text = if shown.is_empty() {
            "cannot change this; it belongs to the list it is borrowed from".to_owned()
        } else {
            format!("cannot change `{shown}`; its items belong to the lists it borrows from")
        };
        let fix = self.given_once(&shown).filter(|_| self.is_whole_local(made)).map_or_else(
            || Fix::help("collect `copy.deepcopy` of each item into a list of its own"),
            |value| {
                let written = self.world.input.sources.text(value).to_owned();
                self.world.copied().fix((&self.of(made), &written), value, "copy it")
            },
        );
        if let Some(local) = self.owner_of(made) {
            self.locals[large(local.0)].kind = Type::Unknown;
        }
        self.fail_with(Code::BorrowedMutation, span, text, fix)
    }

    pub(crate) fn looped_over(&self, changed: Span) -> Option<Span> {
        let text = self.world.input.sources.text(changed);
        let name = text.split(|one: char| !one.is_alphanumeric() && one != '_').next()?;
        let mut found = None;
        each_stmt(self.body, &mut |stmt| {
            if let Written::For { target, items, .. } = &stmt.kind
                && stmt.span.start <= changed.start
                && changed.end <= stmt.span.end
            {
                let mut names = std::collections::BTreeSet::new();
                crate::given::names_in(self.exprs, *target, &mut names);
                if names.iter().any(|one| **one == *name) {
                    found = Some(self.exprs[*items].span);
                }
            }
        });
        found
    }

    fn is_whole_local(&self, made: ExprId) -> bool {
        match self.tree[made].kind {
            ExprKind::Member(of) => self.is_whole_local(of),
            ExprKind::Local(_) => true,
            _ => false,
        }
    }

    fn given_once(&self, name: &str) -> Option<Span> {
        let mut values = Vec::new();
        let is_it = |id: &ast::ExprId| matches!(&self.exprs[*id].kind, Ast::Name(one) if **one == *name);
        each_stmt(self.body, &mut |stmt| match &stmt.kind {
            Written::Assign(targets, value) if targets.iter().any(is_it) => values.push(*value),
            Written::Annotated { target, value: Some(value), .. } if is_it(target) => values.push(*value),
            _ => {}
        });
        match values.as_slice() {
            [value] if !matches!(self.exprs[*value].kind, Ast::Call(_)) => Some(self.exprs[*value].span),
            _ => None,
        }
    }

    fn owner_of(&self, made: ExprId) -> Option<LocalId> {
        match &self.tree[made].kind {
            ExprKind::Local(local) => match self.origins.get(local).and_then(|all| all.first()) {
                Some(from) if self.locals[large(local.0)].name.is_empty() => self.owner_of(*from),
                _ => Some(*local),
            },
            ExprKind::Field(of, _) | ExprKind::Member(of) | ExprKind::Lend(of) => self.owner_of(*of),
            ExprKind::Call(_, args) | ExprKind::Virtual(_, args) => self.owner_of(*args.first()?),
            _ => None,
        }
    }

    pub(crate) fn takes_no_items(&mut self, own: ExprId, (name, mode): (&str, Mode)) -> Checked<()> {
        let is_program = self.world.func(self.id).scope.in_program();
        let borrows = self.world.classes.borrows(&self.of(own));
        if mode != Mode::Change || !is_program || !borrows || matches!(name, "sort" | "reverse" | "clear") {
            return Ok(());
        }
        let span = self.tree[own].span;
        self.changes_lent(own, span)
    }

    pub(crate) fn shares(&self, func: FuncId) -> bool {
        let known = self.world.func(func);
        !known.scope.in_program()
            && self.world.func(self.id).scope.in_program()
            && known.has(&self.world.units[known.scope.unit].module.exprs, "shares")
            && known.params.as_ref().and_then(|params| params.first()).is_some_and(|p| p.mode == Mode::Change)
    }

    pub(crate) fn handed(&mut self, func: FuncId, own: Option<ExprId>, args: &[ExprId]) -> Checked<FuncId> {
        let known = self.world.func(func);
        let (Some(own), Some(other), true) = (own, args.last().copied(), self.shares(func)) else {
            return Ok(func);
        };
        let name = known.name.clone();
        if self.of(own) != self.of(other) {
            return Ok(func);
        }
        let (class, args) = self.class_args(own)?;
        let Some(item) = args.iter().find(|of| !self.world.classes.is_shared(of)) else {
            return Ok(func);
        };
        if self.is_new(other) || self.is_kept_value(other) || self.ends_here(other) {
            return Ok(self.world.method(class, &Name::from(format!("own_{name}"))).unwrap_or(func));
        }
        let span = self.tree[other].span;
        let shown = self.world.input.sources.text(span).to_owned();
        let both = if args.len() > 1 { "dicts" } else { "lists" };
        let text = format!("`{shown}` puts the same {item} objects in both {both} in CPython");
        let fix = Fix::help(format!("use `copy.deepcopy({shown})`"));
        self.fail_with(Code::SharedReference, span, text, fix)
    }

    pub(crate) fn class_args(&self, made: ExprId) -> Checked<(ClassId, Vec<Type>)> {
        let class = self.of(made).class().ok_or(Failed)?;
        Ok((class, self.world.infos[large(class.0)].args.clone()))
    }

    fn is_kept_value(&self, made: ExprId) -> bool {
        let ExprKind::Local(local) = self.tree[made].kind else {
            return false;
        };
        let local = &self.locals[large(local.0)];
        local.name.is_empty() && local.hold == Hold::Own
    }

    pub(crate) fn is_new(&self, made: ExprId) -> bool {
        match &self.tree[made].kind {
            ExprKind::Local(_) | ExprKind::Global(_) | ExprKind::Field(..) | ExprKind::Member(_) => false,
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => !self.world.func(*func).lends,
            ExprKind::Set(_, _, value) | ExprKind::Block(_, value) => {
                self.is_new(*value) || self.is_kept_value(*value)
            }
            _ => true,
        }
    }

    fn gives_parts(&self, of: ExprId) -> bool {
        let is_open = self.of(of).class().is_some_and(|class| {
            let class = &self.world.classes[class];
            class.ends.is_some() || class.is_open || class.is_shared
        });
        let is_made = match &self.tree[of].kind {
            ExprKind::Field(of, _) => self.gives_parts(*of),
            ExprKind::Call(func, _) => !self.world.func(*func).lends,
            _ => false,
        };
        is_made && !is_open
    }

    fn is_own_tuple(&self, of: ExprId) -> bool {
        let is_local = matches!(self.tree[of].kind, ExprKind::Local(_));
        is_local && matches!(self.of(of), Type::Tuple(_)) && !self.lends(of)
    }

    pub(crate) fn lends(&self, made: ExprId) -> bool {
        match &self.tree[made].kind {
            ExprKind::Field(of, _) => !(self.is_own_tuple(*of) || self.gives_parts(*of)),
            ExprKind::Global(_) => true,
            ExprKind::Local(local) => {
                self.is_borrowed(*local) || !self.locals[large(local.0)].name.is_empty()
            }
            ExprKind::Member(of) => matches!(self.of(*of), Type::To(_)) || self.lends(*of),
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => self.world.func(*func).lends,
            ExprKind::Choice(_, then, other) => self.lends(*then) || self.lends(*other),
            ExprKind::Block(_, value) | ExprKind::Set(_, _, value) => self.lends(*value),
            _ => false,
        }
    }
}
