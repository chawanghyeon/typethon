use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Case, Compare, ExprKind as Ast, Literal, Name, Pattern, PatternKind};
use types::{ClassId, Constant, ExprId, ExprKind, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::narrow::{Known, Sides};
use crate::{Checked, Failed};
use declare::kind::narrow::Narrowed;

const SELF_MATCHED: [&str; 7] = ["bytes", "dict", "frozenset", "list", "set", "str", "tuple"];

pub(crate) struct Matched {
    pub(crate) test: Option<ExprId>,
    yes: Known,
    no: Option<Known>,
    binds: Vec<(ast::Name, Span, ExprId)>,
}

impl Matched {
    pub(crate) fn always(binds: Vec<(Name, Span, ExprId)>) -> Self {
        Self { test: None, yes: Known::new(), no: None, binds }
    }
}

impl<'a> FnCx<'_, 'a> {
    pub(super) fn matched(
        &mut self,
        subject: ast::ExprId,
        cases: &'a [Case],
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let cases = self.without_never(subject, cases);
        let made = self.expr(subject)?;
        let mut out = Vec::new();
        let (read, hidden) = self.subject(made, cases, &mut out);
        let (mut ways, mut rows, mut hazy) = (Vec::new(), Vec::new(), Vec::new());
        let of = self.of(read);
        for (at, case) in cases.iter().enumerate() {
            if !self.reached || crate::expr::sequences::is_repeated(&cases[..at], case) {
                let fix = Fix::safe(
                    "remove the case",
                    vec![Edit { span: self.world.input.sources.whole_lines(case.span), text: String::new() }],
                );
                let text = "this case can never run: the cases before it match all it matches";
                self.world.error_with(Code::UnreachablePattern, case.pattern.span, text, fix);
                if self.reached {
                    continue;
                }
                break;
            }
            let (test, mut body) = self.case(case, read, (&mut ways, &mut hazy))?;
            if let (Some(local), Some(at)) = (hidden, self.ends_after(case)) {
                body.insert(at, Stmt { kind: StmtKind::Delete(local), span: case.span });
            }
            rows.push((test, body));
            self.parts_left(&cases[..=at], read, &of);
            self.reached &= self.left_over(&cases[..=at], &of).is_none_or(|left| !left.is_empty());
        }
        if self.reached {
            let raises = !ways.iter().any(|(reached, _)| *reached);
            let left = self.left_over(cases, &of);
            self.not_covered(read, left.as_deref(), (subject, raises))?;
        }
        ways.push((self.reached, std::mem::take(&mut self.narrowed)));
        self.meet(ways);
        self.retyped.extend(hazy);
        let mut rest: Vec<Stmt> = Vec::new();
        for (test, body) in rows.into_iter().rev() {
            rest = match test {
                Some(test) => vec![Stmt { kind: StmtKind::If(test, body, rest), span }],
                None => body,
            };
        }
        out.extend(rest.into_iter().map(|stmt| stmt.kind));
        Ok(out)
    }

    fn parts_left(&mut self, cases: &'a [Case], read: ExprId, of: &Type) {
        let Type::Union(all) = of else { return };
        for one in all.iter() {
            let is_covered = self.left_over(cases, one).is_some_and(|left| left.is_empty());
            let (now, spot) = (self.read(read), self.spot(read));
            let now = self.of(now);
            if let Some(spot) = spot.filter(|_| is_covered && now.members().contains(one)) {
                let left = now.without(|part| part == one);
                self.reached &= left != Type::Never;
                self.narrow(&vec![(spot, left)]);
            }
        }
    }

    fn subject(
        &mut self,
        made: ExprId,
        cases: &'a [Case],
        out: &mut Vec<StmtKind>,
    ) -> (ExprId, Option<LocalId>) {
        let is_captured = self.is_captured(made, cases);
        if !is_captured && self.spot(made).is_some() {
            return (made, None);
        }
        let ends = !is_captured && self.is_new(made) && self.ends_seen(&self.of(made));
        let (local, read) = if is_captured || ends { self.kept(made) } else { self.lent(made) };
        out.push(self.starts(local, made));
        (read, ends.then_some(local))
    }

    fn ends_seen(&self, of: &Type) -> bool {
        self.scope.in_program() && of.class().is_some_and(|class| self.world.classes[class].ends.is_some())
    }

    fn ends_after(&self, case: &Case) -> Option<usize> {
        let mut names = std::collections::BTreeSet::new();
        declare::read::given::captures(&case.pattern, &mut names);
        let of = |name: &Name| self.names.get(name).map(|local| self.locals[large(local.0)].kind.clone());
        let is_plain = names.iter().all(|name| of(name).is_some_and(|of| of.is_register()));
        is_plain.then_some(if case.guard.is_some() { 0 } else { names.len() })
    }

    fn not_covered(
        &mut self,
        read: ExprId,
        left: Option<&[String]>,
        (subject, raises): (ast::ExprId, bool),
    ) -> Checked<()> {
        let at = self.exprs[subject].span;
        let told = match left.and_then(<[String]>::first) {
            Some(left) => self.missing_member(left, at, raises),
            None => self.uncovered(read, at, raises),
        };
        self.reached = told.is_ok() || !raises;
        told
    }

    fn uncovered(&mut self, read: ExprId, span: Span, raises: bool) -> Checked<()> {
        let left = self.read(read);
        let of = self.told_of(left);
        let shown = match of.members() {
            [part, ..] if let Some([first, ..]) = part.constants() => first.to_string(),
            [Type::None, ..] => "None".to_owned(),
            [one @ (Type::Int | Type::Float | Type::Str | Type::Bool | Type::Class(..)), ..]
                if matches!(self.of(read), Type::Union(_)) || of.class().is_some() =>
            {
                format!("{one}()")
            }
            _ => "_".to_owned(),
        };
        self.missing_member(&shown, span, raises)
    }

    fn case(
        &mut self,
        case: &'a Case,
        read: ExprId,
        (ways, hazy): (&mut Vec<(bool, Narrowed)>, &mut Vec<Name>),
    ) -> Checked<(Option<ExprId>, Vec<Stmt>)> {
        self.guard();
        let subject = self.read(read);
        let found = self.pattern(&case.pattern, subject);
        if found.is_err() {
            self.unguard();
        }
        let found = found?;
        self.narrow(&found.yes);
        let (mut binds, mut outer) = (Vec::new(), Vec::new());
        for (name, span, value) in &found.binds {
            let value = self.read(*value);
            let earlier = self.names.get(name).copied();
            let (local, value) = self.captured(name, *span, value);
            outer.extend(earlier.filter(|earlier| *earlier != local).map(|earlier| (name.clone(), earlier)));
            binds.push((local, value));
        }
        let taken: Vec<types::LocalId> = binds.iter().map(|(local, _)| *local).collect();
        binds.sort_by_key(|(local, _)| Some(*local) == self.root_of(read));
        let mut test = found.test;
        if let Some(guard) = case.guard {
            let guard = self.tested(guard);
            if guard.is_err() {
                self.unguard();
            }
            let (guard, (yes, _)) = guard?;
            self.narrow(&yes);
            let guard = binds.drain(..).rev().fold(guard, |then, (local, value)| {
                self.add(ExprKind::Set(local, value, then), Type::Bool, case.span)
            });
            test = Some(match test {
                Some(test) => self.add(ExprKind::And(test, guard), Type::Bool, case.span),
                None => guard,
            });
        }
        let before = self.unguard();
        let mut body: Vec<Stmt> = binds
            .into_iter()
            .map(|(local, value)| Stmt { kind: self.starts(local, value), span: case.span })
            .collect();
        body.extend(self.block(&case.body));
        for (name, earlier) in outer {
            if self.reached {
                hazy.push(name.clone());
            }
            self.names.insert(name, earlier);
        }
        ways.push((self.reached, std::mem::replace(&mut self.narrowed, before)));
        for local in taken {
            let read = self.local_read(local, case.span);
            self.changed(read);
        }
        self.reached = test.is_some();
        if let (Some(no), None) = (&found.no, case.guard) {
            self.reached &= !no.iter().any(|(_, kind)| *kind == Type::Never);
            self.narrow(no);
        }
        Ok((test, body))
    }

    fn root_of(&self, made: ExprId) -> Option<types::LocalId> {
        match &self.tree[made].kind {
            ExprKind::Local(local) => Some(*local),
            ExprKind::Field(of, _) | ExprKind::Member(of) | ExprKind::Into(of) => self.root_of(*of),
            _ => None,
        }
    }

    fn is_captured(&self, made: ExprId, cases: &[Case]) -> bool {
        let Some(root) = self.root_of(made).filter(|_| self.world.classes.is_shared(&self.of(made))) else {
            return false;
        };
        let mut waiting: Vec<&Pattern> =
            cases.iter().filter(|case| case.guard.is_some()).map(|case| &case.pattern).collect();
        while let Some(pattern) = waiting.pop() {
            match &pattern.kind {
                PatternKind::Capture(name, inner) => {
                    if name.as_ref().and_then(|name| self.names.get(name)) == Some(&root) {
                        return true;
                    }
                    waiting.extend(inner.as_deref());
                }
                PatternKind::Class { args, named, .. } => {
                    waiting.extend(args.iter().chain(named.iter().map(|(_, one)| one)));
                }
                PatternKind::Sequence(all) => waiting.extend(all),
                _ => {}
            }
        }
        false
    }

    fn captured(&mut self, name: &Name, span: Span, value: ExprId) -> (types::LocalId, ExprId) {
        let of = self.of(value);
        let is_shared = self.world.classes.is_shared(&of);
        let earlier = self.names.get(name).map(|local| (*local, self.locals[large(local.0)].kind.clone()));
        if let Some((local, kind)) = earlier
            && (kind == of || is_shared && self.world.fits(&of, &kind))
            && let Some(value) = self.fitted(value, &kind)
        {
            let read = self.local_read(local, span);
            self.now_holds(read, value);
            return (local, value);
        }
        let local = self.local(name, of, span);
        if !is_shared {
            self.locals[large(local.0)].hold = types::Hold::Ref;
        }
        self.names.insert(name.clone(), local);
        (local, value)
    }

    pub(crate) fn pattern(&mut self, pattern: &Pattern, subject: ExprId) -> Checked<Matched> {
        let span = pattern.span;
        match &pattern.kind {
            PatternKind::Capture(name, inner) => {
                let mut found = match inner {
                    Some(inner) => self.pattern(inner, subject)?,
                    None => Matched::always(Vec::new()),
                };
                found.binds.extend(name.iter().map(|name| (name.clone(), span, subject)));
                Ok(found)
            }
            PatternKind::Value(value) => self.value_pattern(*value, subject, span),
            PatternKind::Or(all) => self.or_pattern(all, subject, span),
            PatternKind::Class { class, args, named } => {
                self.class_pattern(*class, (args, named), subject, span)
            }
            PatternKind::Sequence(all) => self.sequence_pattern(all, subject, span),
            PatternKind::Star(_) => self.unsupported("a `*` pattern", span),
            PatternKind::Mapping(..) => self.unsupported("a mapping pattern", span),
        }
    }

    fn value_pattern(&mut self, value: ast::ExprId, subject: ExprId, span: Span) -> Checked<Matched> {
        let of = self.of(subject);
        if self.world.is_any(&of) {
            return self.any_value_pattern(value, subject, span);
        }
        if self.is_none(value) {
            if !of.members().contains(&Type::None) {
                return self.fail(Code::InvalidPattern, span, format!("`None` can never match {of}"));
            }
            let test = self.is_member(subject, vec![Type::None], span);
            return Ok(self.told(test, subject, |one| *one == Type::None));
        }
        let made = self.expr(value)?;
        let got = self.of(made);
        let Some(member) = of.members().iter().find(|one| *one.plain() == got).cloned() else {
            let shown = match &self.exprs[value].kind {
                Ast::Literal(Literal::Bool(yes)) => format!("`{}`", if *yes { "True" } else { "False" }),
                _ => format!("a pattern of type {got}"),
            };
            return self.fail(Code::InvalidPattern, span, format!("{shown} can never match {of}"));
        };
        let known = match Constant::of_kind(&self.told_of(made)) {
            Some(value) => self.values_known(subject, std::slice::from_ref(value)),
            None => Sides::default(),
        };
        let seen = self.seen_as(subject, member.clone());
        let mut test = self.compared(Compare::Eq, seen, made, span)?;
        if matches!(of, Type::Union(_)) {
            let is = self.is_member(subject, vec![member.clone()], span);
            test = self.add(ExprKind::And(is, test), Type::Bool, span);
        }
        let (mut yes, no) = known;
        if yes.is_empty() {
            yes.extend(self.spot(subject).map(|spot| (spot, member)));
        }
        let no = (!no.is_empty()).then_some(no);
        Ok(Matched { test: Some(test), yes, no, binds: Vec::new() })
    }

    fn any_value_pattern(&mut self, value: ast::ExprId, subject: ExprId, span: Span) -> Checked<Matched> {
        if self.is_none(value) {
            let (test, (yes, no)) = self.any_tested(subject, &[Type::None], span)?;
            return Ok(Matched { test: Some(test), yes, no: Some(no), binds: Vec::new() });
        }
        let made = self.expr(value)?;
        let test = match self.any_is_flag(subject, made, span)? {
            Some(test) => test,
            None => self.compared(Compare::Eq, subject, made, span)?,
        };
        Ok(Matched { test: Some(test), ..Matched::always(Vec::new()) })
    }

    pub(crate) fn told(&mut self, test: ExprId, subject: ExprId, holds: impl Fn(&Type) -> bool) -> Matched {
        let of = self.of(subject);
        let (yes, no) = match self.spot(subject) {
            Some(spot) => {
                (vec![(spot.clone(), of.without(|one| !holds(one)))], Some(vec![(spot, of.without(&holds))]))
            }
            None => (Known::new(), None),
        };
        Matched { test: Some(test), yes, no, binds: Vec::new() }
    }

    fn or_pattern(&mut self, all: &[Pattern], subject: ExprId, span: Span) -> Checked<Matched> {
        let mut whole: Option<Matched> = None;
        let outer = self.narrowed.clone();
        for one in all {
            let subject = self.read(subject);
            let found = self.pattern(one, subject)?;
            if !found.binds.is_empty() {
                let fix = Fix::help("write one case per alternative");
                let text = "a pattern joined by `|` cannot bind a name yet";
                return self.fail_with(Code::UnsupportedSyntax, one.span, text, fix);
            }
            if let Some(no) = &found.no {
                self.narrow(no);
            }
            whole = Some(match whole {
                None => found,
                Some(before) => {
                    let test = match (before.test, found.test) {
                        (Some(a), Some(b)) => Some(self.add(ExprKind::Or(a, b), Type::Bool, span)),
                        _ => None,
                    };
                    let no = found.no.or(before.no);
                    Matched { test, yes: self.either_known(before.yes, &found.yes), no, binds: Vec::new() }
                }
            });
        }
        self.narrowed = outer;
        whole.ok_or(Failed)
    }

    fn both(&mut self, one: Option<ExprId>, other: Option<ExprId>, span: Span) -> Option<ExprId> {
        match (one, other) {
            (Some(one), Some(other)) => Some(self.add(ExprKind::And(one, other), Type::Bool, span)),
            (one, other) => one.or(other),
        }
    }

    pub(crate) fn joined_pattern(&mut self, whole: &mut Matched, inner: Matched, span: Span) {
        if inner.test.is_some() {
            whole.no = None;
        }
        whole.test = self.both(whole.test, inner.test, span);
        whole.yes.extend(inner.yes);
        whole.binds.extend(inner.binds);
    }

    fn member_written(&self, class: ast::ExprId, of: &Type) -> Option<Type> {
        let decl = self.class_at(class).filter(|decl| !self.world.class_vars(*decl).is_empty())?;
        let is_it =
            |one: &&Type| one.class().is_some_and(|class| self.world.infos[large(class.0)].decl == decl);
        let mut found = of.members().iter().filter(is_it);
        found.next().filter(|_| found.next().is_none()).cloned()
    }

    fn class_pattern(
        &mut self,
        class: ast::ExprId,
        (args, named): (&[Pattern], &[(Name, Pattern)]),
        subject: ExprId,
        span: Span,
    ) -> Checked<Matched> {
        let of = self.of(subject);
        let wanted = match self.member_written(class, &of) {
            Some(wanted) => wanted,
            None if self.world.is_any(&of) => {
                self.classes_tested(class, &of)?.first().cloned().ok_or(Failed)?
            }
            None => declare::kind::kinds::annotated(self.world, &self.scope.clone(), class)?,
        };
        let mut whole = if of == wanted {
            Matched::always(Vec::new())
        } else {
            if !of.members().iter().any(|one| self.world.may_be_both(&wanted, one)) && !self.world.is_any(&of)
            {
                let text =
                    format!("a `{}` pattern can never match {of}", self.world.text(self.scope.unit, class));
                return self.fail(Code::InvalidPattern, self.exprs[class].span, text);
            }
            let (test, (yes, no)) = self.class_tested(subject, std::slice::from_ref(&wanted), span)?;
            Matched { test: Some(test), yes, no: Some(no), binds: Vec::new() }
        };
        if whole.test.is_none() {
            let spot = self.spot(subject);
            whole.no = spot.map(|spot| vec![(spot, Type::Never)]);
        }
        let seen = self.seen_as(subject, wanted.clone());
        let Some(id) = wanted.class().filter(|id| !self.is_self_matched(*id)) else {
            let first = named.first().map(|(_, one)| one).or_else(|| args.get(1));
            if let Some(one) = first.filter(|_| span.in_program()) {
                let name = self.world.text(self.scope.unit, class);
                let text =
                    format!("the pattern `{name}(...)` takes one pattern, for the whole value, and no names");
                return self.fail(Code::InvalidPattern, one.span, text);
            }
            if let [only] = args {
                let inner = self.pattern(only, seen)?;
                self.joined_pattern(&mut whole, inner, span);
            }
            return Ok(whole);
        };
        self.field_patterns(whole, (id, wanted, seen), (args, named), span)
    }

    fn is_self_matched(&self, id: ClassId) -> bool {
        let decl = &self.world.class_decls[self.world.infos[large(id.0)].decl];
        !decl.in_program() && SELF_MATCHED.contains(&&*decl.decl.name)
    }

    fn field_patterns(
        &mut self,
        mut whole: Matched,
        (id, wanted, seen): (ClassId, Type, ExprId),
        (args, named): (&[Pattern], &[(Name, Pattern)]),
        span: Span,
    ) -> Checked<Matched> {
        let fields = self.world.classes[id].fields.clone();
        let places = if args.is_empty() { Some(Vec::new()) } else { self.match_names(id) };
        let Some(places) = places else {
            let text = format!(
                "`{wanted}` has no `__match_args__`, which only `@dataclass` writes, so its pattern takes no positions"
            );
            let fix = Fix::help(format!("name the fields, like `{wanted}(field=...)`"));
            return self.fail_with(Code::InvalidPattern, span, text, fix);
        };
        let place = |name: Option<&Name>| fields.iter().position(|field| Some(&field.name) == name);
        let by_place = args.iter().enumerate().map(|(at, pattern)| (place(places.get(at)), pattern));
        let by_name =
            named.iter().map(|(name, pattern)| (fields.iter().position(|f| f.name == *name), pattern));
        if let Some((name, _)) = named.iter().find(|(name, _)| place(Some(name)).is_none()) {
            let text = format!("`{wanted}` has no field `{name}`");
            return self.fail(Code::InvalidPattern, span, text);
        }
        for (at, pattern) in by_place.chain(by_name).collect::<Vec<_>>() {
            let Some((at, field)) = at.and_then(|at| fields.get(at).map(|field| (at, field))) else {
                let text = format!("`{wanted}` takes at most {} positional patterns", places.len());
                return self.fail(Code::InvalidPattern, span, text);
            };
            let part = self.add(ExprKind::Field(seen, at), field.kind.clone(), span);
            let inner = self.pattern(pattern, part)?;
            self.joined_pattern(&mut whole, inner, span);
        }
        Ok(whole)
    }
}
