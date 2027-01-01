use types::syntax::diagnostics::{Code, Fix, large};
use types::syntax::{self as ast, Name};
use types::{ExprId, ExprKind, LocalId, Type};

use crate::context::FnCx;
use crate::infer::Binding;
use crate::names::classes;
use crate::world::World;
use crate::{Checked, Failed};

impl World<'_> {
    pub(crate) fn is_open_type(&self, of: &Type) -> bool {
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().any(|one| self.is_open_type(one)),
            _ => of.class().is_some_and(|id| {
                let args = &self.infos[large(id.0)].args;
                args.iter().any(|arg| arg.is_unknown() || self.is_open_type(arg))
            }),
        }
    }

    pub(crate) fn like(&self, of: &Type, wanted: &Type) -> Option<Type> {
        let info = |of: &Type| of.class().map(|id| &self.infos[large(id.0)]);
        let own = info(of)?;
        let mut found =
            wanted.members().iter().filter(|one| info(one).is_some_and(|one| one.decl == own.decl));
        found.find(|kind| *kind != of && self.is_closer(kind, of)).cloned()
    }

    fn joined_rows(&self, one: &Type, other: &Type) -> Option<Type> {
        match (one, other) {
            (Type::Tuple(_), Type::Tuple(_)) => self.joined_parts(one, other),
            (Type::None, of) | (of, Type::None) if *of != Type::None && !self.is_open_type(of) => {
                Some(Type::union([of.clone(), Type::None]))
            }
            _ => (one == other).then(|| one.clone()),
        }
    }

    fn is_apart(&self, known: &[Type], new: &[Type]) -> bool {
        let is_settled = |of: &&Type| !of.is_unknown() && !self.is_open_type(of);
        known.iter().all(|one| is_settled(&one))
            && known.iter().zip(new).any(|(one, other)| !self.fits(one, other))
    }

    fn joined_parts(&self, one: &Type, other: &Type) -> Option<Type> {
        let has_none = [one, other].iter().any(|of| of.members().contains(&Type::None));
        match (one, other) {
            _ if self.fits(other, one) => Some(one.clone()),
            _ if self.fits(one, other) => Some(other.clone()),
            (Type::Tuple(all), Type::Tuple(more)) if all.len() == more.len() => {
                let parts = all.iter().zip(more.iter()).map(|(one, other)| self.joined_parts(one, other));
                Some(Type::Tuple(parts.collect::<Option<_>>()?))
            }
            _ => has_none.then(|| Type::union([one.clone(), other.clone()])),
        }
    }

    pub(crate) fn is_closer(&self, new: &Type, old: &Type) -> bool {
        if old.is_unknown() || new == old || !self.is_open_type(new) {
            return true;
        }
        let args = |of: &Type| of.class().map(|id| self.infos[large(id.0)].args.clone()).unwrap_or_default();
        let (new, old) = (args(new), args(old));
        new.len() == old.len()
            && new
                .iter()
                .zip(&old)
                .all(|(new, old)| if new.is_unknown() { old.is_unknown() } else { self.is_closer(new, old) })
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn is_open_type(&self, of: &Type) -> bool {
        self.world.is_open_type(of)
    }

    pub(crate) fn agree(&mut self, all: &[ExprId]) -> Checked<()> {
        let kinds: Vec<Type> = all.iter().map(|one| self.of(*one)).collect();
        let told = all.iter().map(|one| self.agrees_with(*one, &kinds));
        if told.fold(false, |any, one| any | one) { Err(Failed) } else { Ok(()) }
    }

    fn agrees_with(&mut self, one: ExprId, kinds: &[Type]) -> bool {
        let of = self.of(one);
        if !self.is_open_type(&of) {
            return false;
        }
        let ExprKind::Make(parts) = self.tree[one].kind.clone() else {
            let known = kinds.iter().find(|other| self.world.like(&of, other).is_some());
            return known.is_some_and(|known| self.learn_from(one, known));
        };
        let column = |at: usize| {
            let rows = kinds.iter().filter_map(|kind| match kind {
                Type::Tuple(all) if all.len() == parts.len() => Some(all[at].clone()),
                _ => None,
            });
            rows.collect::<Vec<_>>()
        };
        let told = parts.iter().enumerate().map(|(at, part)| self.agrees_with(*part, &column(at)));
        told.fold(false, |any, one| any | one)
    }

    pub(crate) fn borrows_later(&mut self, local: LocalId, wanted: &Type, made: ExprId) -> Checked<()> {
        if wanted.lent().is_some() || !self.world.fits(&self.of(made), wanted) {
            return Ok(());
        }
        let lent = self.joined_sides([made, made], wanted.clone());
        let at = self.locals[large(local.0)].span;
        if lent != *wanted && self.learn(at, lent) { Err(Failed) } else { Ok(()) }
    }

    pub(crate) fn widened_later(&mut self, local: LocalId, wanted: &Type, got: &Type) -> Checked<()> {
        let at = self.locals[large(local.0)].span;
        if self.is_open_type(wanted)
            && let Some(kind) = self.world.like(wanted, got)
        {
            return if self.learn(at, kind) { Err(Failed) } else { Ok(()) };
        }
        let holds_none = wanted.members().contains(&Type::None) || got.members().contains(&Type::None);
        let is_written = self.written.contains(&local);
        if !holds_none || is_written || self.world.fits(got, wanted) || wanted.is_unknown() {
            return Ok(());
        }
        let both = Type::union([wanted.clone(), got.clone()]);
        if self.learn(at, both) { Err(Failed) } else { Ok(()) }
    }

    pub(crate) fn widens(&mut self, held: &Type, made: ExprId, given: ExprId) -> Checked<()> {
        if *held == Type::None && self.holds_more(made, given) { Err(Failed) } else { Ok(()) }
    }

    fn holds_more(&mut self, held: ExprId, value: ExprId) -> bool {
        let (ExprKind::Local(local), got) = (&self.tree[held].kind, self.slot(value)) else {
            return false;
        };
        let info = self.of(held).class().map(|class| &self.world.infos[large(class.0)]);
        let Some((decl, mut args)) = info.map(|info| (info.decl, info.args.clone())) else {
            return false;
        };
        if self.written.contains(local) || args.pop() != Some(Type::None) || got.members() == [Type::None] {
            return false;
        }
        let at = self.locals[large(local.0)].span;
        args.push(Type::union([got, Type::None]));
        let wider = self.world.class_type(decl, args);
        self.learn(at, wider)
    }

    pub(crate) fn told_by_side(&mut self, targets: &[ast::ExprId], value: ast::ExprId) {
        let ([target], ast::ExprKind::Choice { then, other, .. }) = (targets, &self.exprs[value].kind) else {
            return;
        };
        let Some(name) = self.exprs[*target].name() else { return };
        self.forget(std::slice::from_ref(name));
        let local = self.names.get(name).copied();
        let Some(local) = local.filter(|local| self.locals[large(local.0)].kind == Type::None) else {
            return;
        };
        let before = self.world.errors.len();
        for side in [*then, *other] {
            if let Ok(made) = self.expr(side) {
                let got = self.slot(made);
                if self.widened_later(local, &Type::None, &got).is_err() {
                    break;
                }
            }
        }
        self.world.errors.truncate(before);
    }

    pub(crate) fn learn_from(&mut self, made: ExprId, wanted: &Type) -> bool {
        let of = self.of(made);
        if !self.is_open_type(&of) {
            return false;
        }
        match (self.tree[made].kind.clone(), wanted) {
            (ExprKind::Make(parts), _) => {
                let known = wanted.members().iter().find_map(|one| match one {
                    Type::Tuple(all) if all.len() == parts.len() => Some(all.to_vec()),
                    _ => None,
                });
                let known = known.unwrap_or_default();
                let told = parts.iter().zip(&known).map(|(part, of)| self.learn_from(*part, of));
                told.fold(false, |any, one| any | one)
            }
            (ExprKind::Into(inner), _) => self.learn_from(inner, wanted),
            (ExprKind::Local(local), _) => {
                let at = self.locals[large(local.0)].span;
                self.world
                    .like(&of, wanted)
                    .is_some_and(|kind| self.tells_owner(local, &kind) || self.learn(at, kind))
            }
            _ => {
                if let Some((held, whole)) = self.table_around(made, &of, wanted) {
                    return self.learn_from(held, &whole);
                }
                let at = self.tree[made].span;
                self.world.like(&of, wanted).is_some_and(|kind| self.learn(at, kind))
            }
        }
    }

    fn table_around(&mut self, made: ExprId, of: &Type, wanted: &Type) -> Option<(ExprId, Type)> {
        let held = match &self.tree[made].kind {
            ExprKind::Member(inner)
            | ExprKind::Copy(inner)
            | ExprKind::Refer(inner, _)
            | ExprKind::Lend(inner) => {
                return self.table_around(*inner, of, wanted);
            }
            ExprKind::Set(_, _, inner) | ExprKind::Block(_, inner) => {
                return self.table_around(*inner, of, wanted);
            }
            ExprKind::Then(all) => return self.table_around(*all.last()?, of, wanted),
            ExprKind::Call(_, args) => *args.first()?,
            _ => return None,
        };
        let kind = self.of(held);
        let info = &self.world.infos[large(kind.class()?.0)];
        let (decl, mut args) = (info.decl, info.args.clone());
        let known = self.world.like(of, wanted)?;
        let at = args.iter().position(|arg| arg == of)?;
        args[at] = known;
        Some((held, self.world.class_type(decl, args)))
    }

    pub(crate) fn settles_empty(&mut self) -> bool {
        let is_open = |cx: &Self, at: usize| cx.is_open_type(&cx.locals[at].kind);
        let open: Vec<usize> = (0..self.locals.len()).filter(|at| is_open(self, *at)).collect();
        if open.iter().any(|at| !self.locals[*at].name.is_empty()) {
            return false;
        }
        for at in open {
            let local = &self.locals[at];
            let span = local.span;
            let Some(info) = local.kind.class().map(|id| &self.world.infos[large(id.0)]) else {
                continue;
            };
            let (decl, args) = (info.decl, info.args.clone());
            let args = args.into_iter().map(|arg| if arg.is_unknown() { Type::None } else { arg }).collect();
            let kind = self.world.class_type(decl, args);
            if !self.is_open_type(&kind) {
                self.learn(span, kind);
            }
        }
        self.learned
    }

    pub(crate) fn learn_by_method(&mut self, made: ExprId, name: &str, given: &[ast::ExprId]) -> bool {
        let Some(class) = self.of(made).class() else {
            return false;
        };
        let decl = self.world.infos[large(class.0)].decl;
        let home = &self.world.class_decls[decl];
        let counted = home.method(&format!("{name}__{}", given.len()));
        let (Some((_, method, _)), unit) = (counted.or_else(|| home.method(name)), home.unit) else {
            return false;
        };
        let vars = self.world.class_vars(decl);
        let mut binding = Binding { unit, found: vec![None; vars.len()], vars: &vars };
        for (param, id) in method.params.iter().skip(1).zip(given) {
            let before = self.world.errors.len();
            let Ok(value) = self.expr(*id) else {
                if matches!(name, "update" | "extend") {
                    self.world.errors.truncate(before);
                    break;
                }
                return false;
            };
            if self.has_value(*id, value).is_err() {
                return false;
            }
            if let Some(annotation) = param.annotation {
                let got = self.of(value);
                binding.bind(self.world, annotation, &got);
            }
        }
        if let ("update" | "extend", [None], [id, ..]) = (name, binding.found.as_slice(), given) {
            let step = self.steps_over(*id, self.exprs[*id].span).and_then(|step| step.only());
            binding.found = vec![step.ok().map(|item| self.world.unlent(&self.of(item)))];
        }
        let found = binding.found.into_iter().collect();
        self.learn_args(made, decl, found)
    }

    fn learn_args(&mut self, made: ExprId, decl: usize, found: Option<Vec<Type>>) -> bool {
        let Some(args) = found.filter(|args| !args.iter().any(Type::is_unknown)) else {
            return false;
        };
        let kind = self.world.class_type(decl, args.clone());
        if self.is_told_wider(made, &kind) {
            return true;
        }
        let known = self.told_before(made).filter(|known| self.learned && known.len() == args.len());
        let is_apart = known.as_ref().is_some_and(|known| self.world.is_apart(known, &args));
        let joined = known.and_then(|known| {
            known
                .iter()
                .zip(&args)
                .map(|(one, other)| self.world.joined_rows(one, other))
                .collect::<Option<_>>()
        });
        if joined.is_none() && is_apart {
            return true;
        }
        let kind = joined.map_or(kind, |args| self.world.class_type(decl, args));
        self.learn_from(made, &kind)
    }

    fn told_before(&self, made: ExprId) -> Option<Vec<Type>> {
        let ExprKind::Local(local) = self.tree[made].kind else {
            return None;
        };
        let known = self.hints.get(&self.locals[large(local.0)].span.start)?;
        Some(self.world.infos[large(known.class()?.0)].args.clone())
    }

    pub(crate) fn learn_spread(&mut self, rows: &[Vec<ast::ExprId>], held: &[Type]) -> Checked<()> {
        let (mut open, pairs) = (Vec::new(), vec![held.to_vec()]);
        for row in rows {
            if let [whole] = row.as_slice()
                && self.exprs[*whole].name().is_some()
            {
                let made = self.expr(*whole)?;
                if self.is_open_type(&self.of(made)) {
                    open.push(made);
                }
            }
        }
        if open.is_empty() {
            return Ok(());
        }
        let kind = self.pair_told(rows, pairs)?;
        let told = kind.iter().flat_map(|kind| open.iter().map(move |made| (*made, kind)));
        let told: Vec<bool> = told.map(|(made, kind)| self.learn_from(made, kind)).collect();
        if told.contains(&true) { Err(Failed) } else { Ok(()) }
    }

    fn pair_told(&mut self, rows: &[Vec<ast::ExprId>], mut pairs: Vec<Vec<Type>>) -> Checked<Option<Type>> {
        for row in rows {
            let made = row.iter().map(|id| self.expr(*id)).collect::<Checked<Vec<_>>>()?;
            pairs.push(match made[..] {
                [whole] => self.world.args_as(&self.of(whole), classes::DICT).unwrap_or_default().to_vec(),
                _ => made.iter().map(|one| self.slot(*one)).collect(),
            });
        }
        let is_known = |pair: &Vec<Type>| {
            pair.len() == 2 && !pair.iter().any(|of| of.is_unknown() || self.is_open_type(of))
        };
        let known = pairs.into_iter().find(is_known).zip(self.world.library_class(classes::DICT));
        Ok(known.map(|(pair, decl)| self.world.class_type(decl, pair)))
    }

    fn is_told_wider(&self, made: ExprId, kind: &Type) -> bool {
        let args = |of: &Type| of.class().map(|id| self.world.infos[large(id.0)].args.clone());
        let known = self.told_before(made);
        self.learned
            && known.zip(args(kind)).is_some_and(|(known, new)| {
                known != new && known.iter().zip(&new).all(|(known, new)| self.world.fits(new, known))
            })
    }

    pub(crate) fn still_open(&mut self) {
        let is_told = |(_, kind): &(Name, Type)| !kind.is_unknown() && !self.is_open_type(kind);
        if !self.scope.vars.iter().all(is_told) {
            return;
        }
        let open: Vec<usize> =
            (0..self.locals.len()).filter(|at| self.is_open_type(&self.locals[*at].kind)).collect();
        for at in open {
            let local = &self.locals[at];
            if local.name.is_empty() {
                continue;
            }
            let (name, span) = (local.name.clone(), local.span);
            let class = local.kind.class().map(|id| self.world.classes[id].name.clone());
            let class = class.unwrap_or_else(|| "list".into());
            let is_dict = &*class == "dict";
            let held = if is_dict { "str, int" } else { "int" };
            let first = match &*class {
                "dict" => "set a key",
                "set" => "add to it",
                _ => "append to it",
            };
            let text =
                format!("cannot infer the type of `{name}`; {first} or annotate it like `{class}[{held}]`");
            let fix = Fix::help(format!("write `{name}: {class}[...] = ...`"));
            self.world.error_with(Code::MissingAnnotation, span, text, fix);
        }
    }
}
