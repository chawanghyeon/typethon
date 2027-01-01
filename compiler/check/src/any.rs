use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Many};
use types::{ClassId, ExprId, ExprKind, LocalId, Mode, StmtKind, Type};

use crate::context::FnCx;
use crate::names::{Helper, classes, functions, methods};
use crate::world::World;
use crate::{Checked, Failed};

const ANY: &str = "Any";

impl World<'_> {
    pub(crate) fn any_type(&mut self) -> Checked<Type> {
        let decl = self.library_class(ANY).ok_or(Failed)?;
        Ok(self.class_type(decl, Vec::new()))
    }

    pub(crate) fn args_as(&self, of: &Type, name: &str) -> Option<&[Type]> {
        let info = &self.infos[large(of.class()?.0)];
        (self.library_class(name) == Some(info.decl)).then_some(info.args.as_slice())
    }

    pub(crate) fn is_any(&self, of: &Type) -> bool {
        self.args_as(of, ANY).is_some()
    }

    pub(crate) fn goes_into_any(&self, of: &Type) -> bool {
        match of {
            Type::None | Type::Bool | Type::Int | Type::Float | Type::Str => true,
            Type::Tuple(all) | Type::Union(all) => all.iter().all(|one| self.goes_into_any(one)),
            Type::Lent(inner) | Type::To(inner) => self.goes_into_any(inner),
            _ if self.is_any(of) => true,
            _ => match (
                self.args_as(of, classes::LIST),
                self.args_as(of, classes::TUPLE),
                self.args_as(of, classes::DICT),
            ) {
                (Some([item]), _, _) | (_, Some([item]), _) | (_, _, Some([Type::Str, item])) => {
                    self.goes_into_any(item)
                }
                _ => self.stands_for(of).is_some_and(|plain| self.goes_into_any(&plain)),
            },
        }
    }

    pub(crate) fn one_of(&mut self, all: [Type; 2]) -> Type {
        match all.iter().find(|one| self.is_any(one)) {
            Some(any) if all.iter().all(|one| self.goes_into_any(one)) => any.clone(),
            _ => Type::union(all),
        }
    }

    pub(crate) fn holds_any(&mut self, name: &str) -> Checked<Type> {
        let any = self.any_type()?;
        let decl = self.library_class(name).ok_or(Failed)?;
        let args = if name == "dict" { vec![Type::Str, any] } else { vec![any] };
        Ok(self.class_type(decl, args))
    }

    fn title(&self, of: &Type) -> String {
        match (of, self.args_as(of, classes::DICT)) {
            (_, Some([key, item])) => format!("dict[{},{}]", self.title(key), self.title(item)),
            (Type::Union(all), _) => {
                let some: Vec<String> =
                    all.iter().filter(|one| **one != Type::None).map(|one| self.title(one)).collect();
                let whole = if some.len() > 1 { format!("union[{}]", some.join(",")) } else { some.concat() };
                if some.len() < all.len() { format!("nullable[{whole}]") } else { whole }
            }
            _ => of.to_string(),
        }
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn any_shape(&mut self, id: ast::ExprId, wanted: Option<Type>) -> Option<Type> {
        let wanted = wanted?;
        if !self.world.is_any(&wanted) {
            return Some(wanted);
        }
        let name = match &self.exprs[id].kind {
            Ast::List(_) | Ast::Many { how: Many::List, .. } => "list",
            Ast::Dict(_) | Ast::Many { how: Many::Dict, .. } => "dict",
            _ => return Some(wanted),
        };
        self.world.holds_any(name).ok()
    }

    pub(crate) fn opened_any(&mut self, made: ExprId) -> ExprId {
        let (of, span) = (self.of(made), self.tree[made].span);
        if !self.world.is_any(&of) {
            return made;
        }
        let kind = of.class().and_then(|class| self.world.classes[class].fields.first());
        match kind.map(|field| field.kind.clone()) {
            Some(kind) => self.add(ExprKind::Field(made, 0), kind, span),
            None => made,
        }
    }

    fn any_of(&mut self, value: ExprId, span: Span) -> Option<ExprId> {
        let any = self.world.any_type().ok()?;
        let kind = self.world.classes[any.class()?].fields.first()?.kind.clone();
        let value = self.add(ExprKind::Into(value), kind, span);
        Some(self.add(ExprKind::Make(vec![value]), any, span))
    }

    pub(crate) fn made_by(
        &mut self,
        name: Helper,
        args: Vec<Type>,
        given: Vec<ExprId>,
        span: Span,
    ) -> Option<ExprId> {
        let func = self.world.library_for(name, args).ok()?;
        let result = self.result_of(func, span).ok()?;
        Some(self.add(ExprKind::Call(func, given), result, span))
    }

    pub(crate) fn any_from(&mut self, made: ExprId) -> Option<ExprId> {
        let (of, span) = (self.of(made), self.tree[made].span);
        if !self.world.goes_into_any(&of) {
            return None;
        }
        match &of {
            Type::None | Type::Bool | Type::Int | Type::Float | Type::Str => self.any_of(made, span),
            Type::Lent(inner) | Type::To(inner) => {
                let seen = self.add(ExprKind::Member(made), (**inner).clone(), span);
                self.any_from(seen)
            }
            Type::Union(_) => self.member_into_any(made),
            Type::Tuple(_) => {
                let many = self.world.holds_any(classes::TUPLE).ok()?;
                let many = self.fitted(made, &many)?;
                self.any_of(many, span)
            }
            _ if self.world.stands_for(&of).is_some() => {
                let plain = self.plain(made).ok()?;
                self.any_from(plain)
            }
            _ => self.many_into_any(made, &of, span),
        }
    }

    fn many_into_any(&mut self, made: ExprId, of: &Type, span: Span) -> Option<ExprId> {
        let names = [
            ("list", functions::ANY_OF_LIST),
            ("dict", functions::ANY_OF_DICT),
            ("tuple", functions::ANY_OF_MANY),
        ];
        let (name, maker) = names.into_iter().find(|(name, _)| self.world.args_as(of, name).is_some())?;
        let item = self.world.args_as(of, name)?.last()?.clone();
        if name != "tuple" && self.world.is_any(&item) && self.is_new(made) {
            let maker = if name == "list" { functions::ANY_OF_ROWS } else { functions::ANY_OF_TABLE };
            return self.library(maker, vec![made], span).ok();
        }
        self.made_by(maker, vec![item], vec![made], span)
    }

    fn member_into_any(&mut self, made: ExprId) -> Option<ExprId> {
        let span = self.tree[made].span;
        self.by_member(made, span, |cx, one| cx.any_from(one).ok_or(Failed)).ok()
    }

    pub(crate) fn read_as(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let span = self.tree[made].span;
        if !self.is_readable(wanted) {
            return None;
        }
        let start = self.library(functions::NEW_FAULTS, Vec::new(), span).ok()?;
        let (faults, faults_read) = self.kept(start);
        let (whole, whole_read) = self.lent(made);
        let value = self.read_any(whole_read, faults_read, wanted)?;
        let (local, out) = self.kept(value);
        let title = self.world.title(wanted);
        let title = self.text_literal(&title, span);
        let finish = self.library(functions::FINISH_FAULTS, vec![faults_read, title], span).ok()?;
        let before = vec![
            self.starts(faults, start),
            self.starts(whole, made),
            StmtKind::Set(local, value),
            StmtKind::Expr(finish),
        ];
        Some(self.blocked(before, out, span))
    }

    fn is_readable(&self, of: &Type) -> bool {
        match of {
            Type::None | Type::Bool | Type::Int | Type::Float | Type::Str => true,
            Type::Tuple(all) | Type::Union(all) => all.iter().all(|one| self.is_readable(one)),
            _ if self.world.is_any(of) => true,
            _ => {
                let names = ["list", "set", "tuple", "dict"];
                match names.iter().find_map(|name| self.world.args_as(of, name)) {
                    Some([item] | [Type::Str, item]) => self.is_readable(item),
                    _ => false,
                }
            }
        }
    }

    pub(crate) fn read_any(&mut self, made: ExprId, faults: ExprId, wanted: &Type) -> Option<ExprId> {
        let span = self.tree[made].span;
        let name = match wanted {
            Type::None => functions::TO_NONE,
            Type::Bool => functions::TO_BOOL,
            Type::Int => functions::TO_INT,
            Type::Float => functions::TO_FLOAT,
            Type::Str => functions::TO_STR,
            Type::Tuple(all) => return self.parts_read(made, faults, all),
            Type::Union(all) => return self.member_read(made, faults, (wanted, all)),
            _ if self.world.is_any(wanted) => return Some(made),
            _ => {
                let names = [
                    ("list", functions::TO_LIST),
                    ("set", functions::TO_SET),
                    ("tuple", functions::TO_MANY),
                    ("dict", functions::TO_DICT),
                ];
                let known = names.iter().find(|(name, _)| self.world.args_as(wanted, name).is_some())?;
                let item = self.world.args_as(wanted, known.0)?.last()?.clone();
                return self.made_by(known.1, vec![item], vec![made, faults], span);
            }
        };
        self.library(name, vec![made, faults], span).ok()
    }

    fn part_read(
        &mut self,
        faults: ExprId,
        name: &str,
        read: impl FnOnce(&mut Self) -> Option<ExprId>,
    ) -> Option<ExprId> {
        let span = self.tree[faults].span;
        let name = self.text_literal(name, span);
        let enter = self.library(functions::ENTER_PART, vec![faults, name], span).ok()?;
        let value = read(self)?;
        let (local, out) = self.kept(value);
        let leave = self.library(functions::LEAVE_PART, vec![faults], span).ok()?;
        let all = vec![StmtKind::Expr(enter), StmtKind::Set(local, value), StmtKind::Expr(leave)];
        Some(self.blocked(all, out, span))
    }

    pub(crate) fn raw_read(&mut self, made: &[ExprId]) -> Checked<ExprId> {
        let [value, faults, holder] = made[..] else {
            return Err(Failed);
        };
        let class = self.of(holder).class().ok_or(Failed)?;
        let item = self.world.infos[large(class.0)].args.last().cloned().ok_or(Failed)?;
        self.read_any(value, faults, &item).ok_or(Failed)
    }

    fn parts_read(&mut self, made: ExprId, faults: ExprId, all: &[Type]) -> Option<ExprId> {
        let span = self.tree[made].span;
        let count = self.literal_int(i64::try_from(all.len()).ok()?, span);
        let list = self.library(functions::TO_PARTS, vec![made, count, faults], span).ok()?;
        let (local, read) = self.lent(list);
        let spot = self.method_of(read, methods::AT_SPOT)?;
        let mut parts = Vec::new();
        for (one, at) in all.iter().zip(0..) {
            let place = self.literal_int(at, span);
            let part = self.send(spot, read, vec![place], span).ok()?;
            parts.push(self.part_read(faults, &at.to_string(), |cx| cx.read_any(part, faults, one))?);
        }
        let start = self.starts(local, list);
        let whole = self.add(ExprKind::Make(parts), Type::Tuple(all.into()), span);
        Some(self.blocked(vec![start], whole, span))
    }

    fn kind_name(&self, of: &Type) -> String {
        let shown = of.to_string();
        let name = shown.split('[').next().unwrap_or_default();
        if *of == Type::None { "NoneType".to_owned() } else { name.to_owned() }
    }

    fn member_read(
        &mut self,
        made: ExprId,
        faults: ExprId,
        (whole, all): (&Type, &[Type]),
    ) -> Option<ExprId> {
        let span = self.tree[made].span;
        let some: Vec<&Type> = all.iter().filter(|one| **one != Type::None).collect();
        let mut out = if let [only] = some[..] {
            let read = self.read_any(made, faults, only)?;
            self.add(ExprKind::Into(read), whole.clone(), span)
        } else {
            self.any_member_read(made, faults, (whole, &some))?
        };
        let is_many = some.len() > 1;
        for one in all.iter().filter(|one| is_many || **one == Type::None) {
            let name = self.kind_name(one);
            let name = self.text_literal(&name, span);
            let is = self.library(functions::ANY_IS_KIND, vec![made, name], span).ok()?;
            let read = self.read_any(made, faults, one)?;
            let read = self.add(ExprKind::Into(read), whole.clone(), span);
            out = self.add(ExprKind::Choice(is, read, out), whole.clone(), span);
        }
        Some(out)
    }

    fn faults_counted(&mut self, faults: ExprId, span: Span) -> Option<(LocalId, ExprId, ExprId)> {
        let count = self.library(functions::COUNT_FAULTS, vec![faults], span).ok()?;
        let (local, read) = self.kept(count);
        Some((local, count, read))
    }

    fn any_member_read(
        &mut self,
        made: ExprId,
        faults: ExprId,
        (whole, some): (&Type, &[&Type]),
    ) -> Option<ExprId> {
        let span = self.tree[made].span;
        let (start, count, start_read) = self.faults_counted(faults, span)?;
        let mut out: Option<ExprId> = None;
        for one in some.iter().rev() {
            let (before, count, before_read) = self.faults_counted(faults, span)?;
            let title = self.world.title(one);
            let read = self.part_read(faults, &title, |cx| cx.read_any(made, faults, one))?;
            let read = self.add(ExprKind::Into(read), whole.clone(), span);
            let (value, value_read) = self.kept(read);
            let passes = self.library(functions::PASSES, vec![faults, before_read, start_read], span).ok()?;
            let rest = out.unwrap_or(value_read);
            let picked = self.add(ExprKind::Choice(passes, value_read, rest), whole.clone(), span);
            let all = vec![StmtKind::Set(before, count), StmtKind::Set(value, read)];
            out = Some(self.blocked(all, picked, span));
        }
        Some(self.blocked(vec![StmtKind::Set(start, count)], out?, span))
    }

    pub(crate) fn any_seen(&mut self, made: ExprId, kind: &Type) -> Option<ExprId> {
        let span = self.tree[made].span;
        let is_number = matches!(kind, Type::Union(all) if **all == [Type::Int, Type::Float]);
        let name = match kind {
            Type::Int => functions::SEEN_INT,
            Type::Union(_) if is_number => functions::SEEN_NUMBER,
            Type::Bool | Type::Float | Type::Str | Type::None => {
                let opened = self.opened_any(made);
                return Some(self.add(ExprKind::Member(opened), kind.clone(), span));
            }
            _ if self.world.args_as(kind, classes::LIST).is_some() => functions::SEEN_ROWS,
            _ if self.world.args_as(kind, classes::DICT).is_some() => functions::SEEN_TABLE,
            _ => return None,
        };
        self.library(name, vec![made], span).ok()
    }

    pub(crate) fn any_tested(
        &mut self,
        made: ExprId,
        wanted: &[Type],
        span: Span,
    ) -> Checked<crate::tests::Tested> {
        let opened = self.opened_any(made);
        let all = self.of(opened);
        let holds = |member: &Type, one: &Type| {
            let held = self.world.args_as(member, classes::HELD).and_then(|args| args.first());
            held.unwrap_or(member) == one || (*member == Type::Bool && *one == Type::Int)
        };
        let is_wanted = |member: &&Type| wanted.iter().any(|one| holds(member, one));
        let members: Vec<Type> = all.members().iter().filter(is_wanted).cloned().collect();
        if members.is_empty() {
            let text = "an `Any` is never one of these, so the test has one answer";
            return self.fail(types::syntax::diagnostics::Code::ImplicitTruthiness, span, text);
        }
        let known = Type::union(wanted.to_vec());
        let spot = self.tested_spot(made).filter(|_| self.any_seen(made, &known).is_some());
        let yes = spot.map(|spot| (spot, known)).into_iter().collect();
        Ok((self.is_member(opened, members, span), (yes, Vec::new())))
    }

    pub(crate) fn any_is_flag(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let is_flag = |id: ExprId| matches!(self.tree[id].kind, ExprKind::Literal(Literal::Bool(_)));
        if !self.world.is_any(&self.of(left)) || !is_flag(right) {
            return Ok(None);
        }
        self.library(functions::ANY_IS, vec![left, right], span).map(Some)
    }

    pub(crate) fn any_changes(&mut self, at: ExprId) -> Option<ExprId> {
        let ExprKind::Call(func, args) = &self.tree[at].kind else {
            return None;
        };
        let (func, args) = (*func, args.clone());
        let own = *args.first()?;
        let known = self.world.func(func);
        if known.scope.in_program() || !self.world.is_any(&self.of(own)) {
            return None;
        }
        let name = known.name.to_string();
        let changed = match &*name {
            name if name == functions::SEEN_ROWS.text() => {
                self.world.library(functions::CHANGED_ROWS).ok()?
            }
            name if name == functions::SEEN_TABLE.text() => {
                self.world.library(functions::CHANGED_TABLE).ok()?
            }
            _ if name.ends_with("__getitem__") => self.any_method("__changed__")?,
            _ => return None,
        };
        self.result_of(changed, self.tree[at].span).ok()?;
        self.tree.turn(at, ExprKind::Call(changed, args));
        Some(own)
    }

    pub(crate) fn any_behind(&self, made: ExprId) -> ExprId {
        if !self.scope.in_program() {
            return made;
        }
        let own = match &self.tree[made].kind {
            ExprKind::Call(func, args) if self.world.func(*func).name.starts_with("seen_") => args.first(),
            ExprKind::Member(of) => match &self.tree[*of].kind {
                ExprKind::Field(own, 0) => Some(own),
                _ => None,
            },
            _ => None,
        };
        own.copied().filter(|own| self.world.is_any(&self.of(*own))).unwrap_or(made)
    }

    pub(crate) fn table_of_any(&mut self, id: ast::ExprId, span: Span) -> Option<ExprId> {
        self.world.special(self.scope.unit, ANY)?;
        let made = self.expr(id).ok()?;
        if !self.world.is_any(&self.of(made)) {
            return None;
        }
        self.library(functions::ANY_TABLE, vec![made], span).ok()
    }

    fn any_method(&mut self, name: &str) -> Option<types::FuncId> {
        let class: ClassId = self.world.any_type().ok()?.class()?;
        self.world.method(class, name)
    }

    pub(crate) fn is_any_read(&self, local: types::LocalId) -> bool {
        self.modes.get(large(local.0)) == Some(&Mode::Read)
            && self.world.is_any(&self.locals[large(local.0)].kind)
    }

    pub(crate) fn abstract_named(&self, id: ast::ExprId) -> Option<types::syntax::Name> {
        let Ast::Name(name) = &self.exprs[id].kind else {
            return None;
        };
        self.world.special(self.scope.unit, name).filter(|name| !kinds_fitting(name).is_empty())
    }

    pub(crate) fn abstract_tested(&mut self, name: &str, of: &Type) -> Checked<Vec<Type>> {
        let mut found = Vec::new();
        for kind in kinds_fitting(name) {
            if *kind == "str" {
                found.push(Type::Str);
            } else if self.world.is_any(of) && ["list", "dict", "tuple"].contains(kind) {
                found.push(self.world.holds_any(kind)?);
            }
            let is_it = |one: &&Type| self.world.args_as(one, kind).is_some();
            found.extend(of.members().iter().filter(is_it).cloned());
        }
        found.extend(of.members().iter().filter(|one| self.world.takes_part(one, name)).cloned());
        Ok(found)
    }

    pub(crate) fn told_by_store(&self, made: ExprId, wanted: &[Type]) -> bool {
        let ExprKind::Member(of) = self.tree[made].kind else {
            return false;
        };
        let of = self.of(of);
        wanted.iter().any(|one| of.members().contains(one))
    }
}

fn kinds_fitting(name: &str) -> &'static [&'static str] {
    match name {
        "Mapping" | "MutableMapping" => &["dict"],
        "Sequence" => &["list", "tuple", "str"],
        "MutableSequence" => &["list"],
        "Set" => &["set", "frozenset"],
        "MutableSet" => &["set"],
        "Iterable" => &["list", "tuple", "dict", "set", "frozenset", "str"],
        _ => &[],
    }
}
