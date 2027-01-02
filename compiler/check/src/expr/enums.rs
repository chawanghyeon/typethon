use std::sync::Arc;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, Name, PatternKind};
use types::{ClassId, ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::expr::derive::answered;
use crate::stmt::sources::{Gives, Source};
use crate::{Checked, Failed};
use declare::class::enums::{Held, Members};
use declare::func::funcs::Derive;
use declare::name::names::functions;

const LISTING: [&str; 15] = [
    "tuple",
    "len",
    "max",
    "min",
    "sorted",
    "sum",
    "any",
    "all",
    "list",
    "set",
    "frozenset",
    "dict",
    "zip",
    "enumerate",
    "reversed",
];

const ANY_KINDS: [&str; 8] = ["None", "bool()", "int()", "float()", "str()", "list()", "dict()", "tuple()"];

fn tried(cases: &[ast::Case]) -> Vec<&ast::Pattern> {
    let plain = cases.iter().filter(|case| case.guard.is_none());
    let mut waiting: Vec<&ast::Pattern> = plain.map(|case| &case.pattern).collect();
    let mut found = Vec::new();
    while let Some(pattern) = waiting.pop() {
        match &pattern.kind {
            PatternKind::Or(all) => waiting.extend(all),
            PatternKind::Capture(_, Some(inner)) => waiting.push(inner),
            _ => found.push(pattern),
        }
    }
    found
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn lists_members(&mut self, call: &ast::Call) {
        let is_listing = match &self.exprs[call.callee].kind {
            Ast::Name(name) => LISTING.contains(&&**name) && self.is_unhidden(name),
            Ast::Attribute(_, name) => matches!(&**name, "join" | "extend" | "update" | "fromkeys"),
            _ => false,
        };
        for id in call.args.iter().filter(|_| is_listing) {
            if self.enum_named(*id).is_some() {
                self.reading.members.insert(self.exprs[*id].span.start);
            }
        }
    }

    pub(crate) fn members_listed(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        let class = self.class_called(name).ok_or(Failed)?;
        let members = self.world.members_of(class).ok_or(Failed)?;
        let source = self.each_member((class, members), span)?;
        let step = self.step_of(source, span);
        self.gathered(ast::Many::List, step, None, span)
    }

    pub(crate) fn enum_named(&mut self, id: ast::ExprId) -> Option<(ClassId, Arc<Members>)> {
        let class = match &self.exprs[id].kind {
            Ast::Name(name) => self.class_called(name)?,
            Ast::Attribute(..) => self.plain_class(id)?,
            _ => return None,
        };
        self.world.members_of(class).map(|members| (class, members))
    }

    pub(super) fn class_attribute(
        &mut self,
        of: ast::ExprId,
        name: &Name,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let (Ast::Name(class) | Ast::Attribute(_, class)) = &self.exprs[of].kind else {
            return Ok(None);
        };
        let own = self.exprs[of].name().and_then(|name| self.own_class(name));
        let Some(id) = own.or_else(|| self.plain_class(of)) else {
            let decl = self.class_at(of);
            return Ok(decl.and_then(|decl| self.constant_of(decl, name)));
        };
        if let Some(at) = self.world.members_of(id).and_then(|members| members.place(name)) {
            return Ok(Some(self.member(id, at, span)));
        }
        if &**name == "__name__" {
            let shown = self.world.classes[id].name.clone();
            return Ok(Some(self.text_literal(&shown, span)));
        }
        if let Some(made) = self.class_constant(id, name) {
            return Ok(Some(made));
        }
        if self.has_constant(id, name) {
            return Err(Failed);
        }
        match self.listed_fields(id, name, span)? {
            Some(made) => Ok(Some(made)),
            None => self.no_attribute((class, id), name, span),
        }
    }

    fn listed_fields(&mut self, class: ClassId, name: &Name, span: Span) -> Checked<Option<ExprId>> {
        let of = self.world.own_type(class);
        match &**name {
            "_fields" => Ok(self.field_names(&of, span)),
            "__dataclass_fields__" if self.world.data_home(&of).is_some() => {
                self.field_table(&of, span).map(Some)
            }
            _ => Ok(None),
        }
    }

    fn no_attribute<T>(&mut self, (class, id): (&Name, ClassId), name: &Name, span: Span) -> Checked<T> {
        let members = self.world.members_of(id);
        let what = if members.is_some() { "member" } else { "attribute" };
        let known: Vec<String> =
            members.iter().flat_map(|found| &found.all).map(|(name, _)| name.to_string()).collect();
        let fix = declare::name::near::not_kept(name).or_else(|| self.world.near_fix(span, name, &known));
        self.fail_near(Code::UnresolvedAttribute, span, format!("`{class}` has no {what} `{name}`"), fix)
    }

    fn member(&mut self, class: ClassId, at: usize, span: Span) -> ExprId {
        let number = self.world.members_of(class).map_or(0, |members| members.bit(at));
        let at = self.literal_int(number, span);
        self.add(ExprKind::Make(vec![at]), self.world.own_type(class), span)
    }

    pub(crate) fn held_value(&mut self, members: &Members, at: usize, span: Span) -> Checked<ExprId> {
        match &members.all[at].1 {
            Held::Known(value) => self.literal(value, span),
            Held::Written(id) => {
                let outer = (self.scope.unit, self.exprs);
                (self.scope.unit, self.exprs) = (members.unit, &self.world.units[members.unit].module.exprs);
                let made = self.expr(*id);
                (self.scope.unit, self.exprs) = outer;
                made
            }
        }
    }

    pub(crate) fn value_type(&mut self, members: &Members, span: Span) -> Checked<Type> {
        let mut all = Vec::new();
        for at in 0..members.all.len() {
            let made = self.held_value(members, at, span)?;
            all.push(self.of(made));
        }
        Ok(Type::union(all))
    }

    pub(crate) fn member_attribute(
        &mut self,
        made: ExprId,
        name: &str,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let how = match name {
            "name" | "_name_" => Derive::Label,
            "value" | "_value_" => Derive::Value,
            _ => return self.member_part(made, name, span),
        };
        let of = self.of(made);
        let members = of.class().and_then(|class| self.world.members_of(class));
        let Some(members) = members.filter(|members| !members.is_bits) else {
            return Ok(None);
        };
        if how == Derive::Value
            && let Some(made) = self.member_part(made, "_value_", span)?
        {
            return Ok(Some(made));
        }
        let gives = if how == Derive::Label { Type::Str } else { self.value_type(&members, span)? };
        let func = self.world.derived_as(how, &of, (None, gives.clone()));
        Ok(Some(self.add(ExprKind::Call(func, vec![made]), gives, span)))
    }

    pub(crate) fn plain(&mut self, made: ExprId) -> Checked<ExprId> {
        if self.world.stands_for(&self.of(made)).is_none() {
            return Ok(made);
        }
        let span = self.tree[made].span;
        self.member_attribute(made, "value", span)?.ok_or(Failed)
    }

    pub(crate) fn enum_found(
        &mut self,
        (class, members): (ClassId, Arc<Members>),
        by: ast::ExprId,
        by_name: bool,
        span: Span,
    ) -> Checked<ExprId> {
        if members.is_bits && !by_name {
            return self.flag_made(class, by, span);
        }
        let gives = self.world.own_type(class);
        let takes = if by_name { Type::Str } else { self.value_type(&members, span)? };
        let made = self.expr(by)?;
        let how = if by_name { Derive::Named } else { Derive::Find };
        let is_either = self.of(made).members().contains(&gives);
        let found = |cx: &mut Self, made: ExprId| {
            if cx.of(made) == gives {
                return Ok(made);
            }
            let Some(given) = cx.fitted(made, &takes) else {
                let text = format!("`{}` takes {takes}, got {}", cx.world.classes[class].name, cx.of(made));
                return cx.fail(Code::InvalidArgumentType, cx.exprs[by].span, text);
            };
            let func = cx.world.derived_as(how, &gives, (Some(takes.clone()), gives.clone()));
            Ok(cx.add(ExprKind::Call(func, vec![given]), gives.clone(), span))
        };
        if is_either { self.by_member(made, span, found) } else { found(self, made) }
    }

    pub(super) fn enum_body(&mut self, how: Derive, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let class = of.class().ok_or(Failed)?;
        let members = self.world.members_of(class).ok_or(Failed)?;
        let given = self.given(0, span);
        let wanted = self.world.func(self.id).result.clone().ok_or(Failed)?;
        let mut out = Vec::new();
        let all = members.all.iter().enumerate().map(|(at, (name, _))| (at, name));
        let others = members.aliases.iter().map(|(name, at)| (*at, name)).filter(|_| how == Derive::Named);
        for (at, name) in all.chain(others) {
            let known = match how {
                Derive::Label | Derive::Named => self.text_literal(name, span),
                _ => self.held_value(&members, at, span)?,
            };
            let number = self.literal_int(i64::try_from(at).unwrap_or(0), span);
            let (test, answer) = if let Derive::Label | Derive::Value = how {
                let place = self.add(ExprKind::Field(given, 0), Type::Int, span);
                (self.add(ExprKind::Compare(Compare::Eq, place, number), Type::Bool, span), known)
            } else {
                (self.compared(Compare::Eq, given, known, span)?, self.member(class, at, span))
            };
            let answer = self.fitted(answer, &wanted).ok_or(Failed)?;
            out.push(answered(test, answer, span));
        }
        let shown = self.repr_text(given, span)?;
        let name = self.world.class_decls[self.world.infos[large(class.0)].decl].decl.name.clone();
        let name = self.text_literal(&name, span);
        let fails = if how == Derive::Named { functions::FAIL_NO_NAME } else { functions::FAIL_NO_MEMBER };
        out.push(StmtKind::Expr(self.library(fails, vec![shown, name], span)?));
        Ok(out)
    }

    pub(crate) fn each_member(
        &mut self,
        (class, members): (ClassId, Arc<Members>),
        span: Span,
    ) -> Checked<Source> {
        if members.is_bits {
            let none = self.no_bits(class, span);
            let all = self.part_of(none, "singles", Vec::new(), span)?;
            return self.object_source(all, span);
        }
        let (local, start, read) = self.places(span);
        let count = self.literal_int(i64::try_from(members.all.len()).unwrap_or(0), span);
        let more = self.add(ExprKind::Compare(Compare::Less, read, count), Type::Bool, span);
        let test = self.stepped(local, 1, more, span);
        let made = self.add(ExprKind::Make(vec![read]), self.world.own_type(class), span);
        Ok(Source::new(vec![start], test, Gives::One(made)))
    }

    pub(crate) fn member_count(&mut self, id: ast::ExprId, span: Span) -> Option<ExprId> {
        let (_, members) = self.enum_named(id)?;
        let is_counted = |value: &Literal| {
            !members.is_bits || matches!(value, Literal::Int(n) if *n > 0 && n & (n - 1) == 0)
        };
        let others = members.all.len() - members.known().count();
        let count = members.known().filter(|(_, value)| is_counted(value)).count() + others;
        Some(self.literal_int(i64::try_from(count).unwrap_or(0), span))
    }

    fn kinds_left(&self, cases: &[ast::Case], of: &Type) -> Option<Vec<String>> {
        if self.is_row(of) {
            return crate::expr::sequences::lengths_left(cases);
        }
        if self.world.is_any(of) {
            return self.any_left(cases);
        }
        of.class().and_then(|class| self.classes_left(cases, class))
    }

    fn any_left(&self, cases: &[ast::Case]) -> Option<Vec<String>> {
        let mut left: Vec<&str> = ANY_KINDS.to_vec();
        let is_whole = |one: &ast::Pattern| matches!(one.kind, PatternKind::Capture(_, None));
        for pattern in tried(cases) {
            let id = match &pattern.kind {
                PatternKind::Value(id) => *id,
                PatternKind::Class { class, args, named }
                    if named.is_empty() && args.iter().all(is_whole) =>
                {
                    *class
                }
                _ => continue,
            };
            let shown = self.world.text(self.scope.unit, id);
            left.retain(|one| one.trim_end_matches("()") != shown && !(shown == "int" && *one == "bool()"));
        }
        (left.len() < ANY_KINDS.len()).then(|| left.into_iter().map(str::to_owned).collect())
    }

    pub(crate) fn left_over(&mut self, cases: &'a [ast::Case], of: &Type) -> Option<Vec<String>> {
        let members = of.class().and_then(|class| self.world.members_of(class));
        if members.as_ref().is_some_and(|members| members.is_bits) {
            return None;
        }
        let mut left: Vec<String> = match &members {
            Some(members) => members.all.iter().map(|(name, _)| format!("{of}.{name}")).collect(),
            None if *of == Type::Bool => vec!["True".to_owned(), "False".to_owned()],
            None => return self.kinds_left(cases, of),
        };
        for pattern in tried(cases) {
            let PatternKind::Value(id) = pattern.kind else { continue };
            let mut shown = self.world.text(self.scope.unit, id).to_owned();
            if let (Some(members), Ast::Attribute(_, name)) = (&members, &self.exprs[id].kind)
                && let Some(at) = members.place(name)
            {
                shown = format!("{of}.{}", members.all[at].0);
            }
            left.retain(|one| *one != shown);
        }
        Some(left)
    }

    pub(crate) fn missing_member(&mut self, left: &str, span: Span, raises: bool) -> Checked<()> {
        let does = if raises { "raises" } else { "does nothing" };
        let help = || Fix::help(format!("add `case {left}:` that {does}"));
        let text = if left == "_" {
            "the cases do not cover every value".to_owned()
        } else {
            format!("the cases do not cover `{left}`")
        };
        let fix = self.world.case_added(left, span).unwrap_or_else(help);
        self.fail_with(Code::NonExhaustiveMatch, span, text, fix)
    }
}
