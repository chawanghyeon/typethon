use std::sync::Arc;

use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{
    self as ast, Compare, ExprKind as Ast, Literal, Name, PatternKind, StmtKind as Written, Unary,
};
use types::{ClassId, ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::derive::answered;
use crate::funcs::{Derive, has};
use crate::sources::{Gives, Source};
use crate::world::World;
use crate::{Checked, Failed};

#[derive(Clone)]
enum Held {
    Known(Literal),
    Written(ast::ExprId),
}

pub(crate) struct Members {
    all: Vec<(Name, Held)>,
    aliases: Vec<(Name, usize)>,
    unit: usize,
    stands: Option<Type>,
    passes: bool,
}

impl Members {
    pub(crate) fn place(&self, name: &str) -> Option<usize> {
        let alias = self.aliases.iter().find(|(known, _)| **known == *name).map(|(_, at)| *at);
        self.all.iter().position(|(known, _)| **known == *name).or(alias)
    }

    fn add(&mut self, name: &Name, held: Held, exprs: &ast::Exprs) {
        let same = |(known, other): &(Name, Held)| match (&held, other) {
            (Held::Known(value), Held::Known(other)) => value == other,
            (Held::Written(id), _) => matches!(&exprs[*id].kind, Ast::Name(name) if name == known),
            _ => false,
        };
        match self.all.iter().position(same) {
            Some(at) => self.aliases.push((name.clone(), at)),
            None => self.all.push((name.clone(), held)),
        }
    }

    fn next(&self, name: &Name) -> Literal {
        if self.stands == Some(Type::Str) {
            return Literal::Str(name.to_lowercase().into());
        }
        let numbers = self.all.iter().filter_map(|(_, held)| match held {
            Held::Known(Literal::Int(n)) => Some(*n),
            _ => None,
        });
        Literal::Int(numbers.max().unwrap_or(0) + 1)
    }
}

fn is_auto(exprs: &ast::Exprs, id: ast::ExprId) -> bool {
    matches!(&exprs[id].kind, Ast::Call(call) if call.args.is_empty() && has(exprs, &[call.callee], "auto"))
}

fn known(exprs: &ast::Exprs, id: ast::ExprId) -> Held {
    match &exprs[id].kind {
        Ast::Literal(value) => Held::Known(value.clone()),
        Ast::Unary(Unary::Neg, inner) => match exprs[*inner].kind {
            Ast::Literal(Literal::Int(n)) => Held::Known(Literal::Int(-n)),
            _ => Held::Written(id),
        },
        _ => Held::Written(id),
    }
}

impl World<'_> {
    pub(crate) fn members_of(&self, class: ClassId) -> Option<Arc<Members>> {
        self.infos[large(class.0)].members.clone()
    }

    pub(crate) fn is_members(&self, decl_at: usize) -> bool {
        self.lineage(decl_at).iter().any(|at| {
            let decl = &self.class_decls[*at];
            decl.unit > 0 && has(&self.units[decl.unit].module.exprs, &decl.decl.decorators, "members")
        })
    }

    pub(crate) fn note_members(&mut self, class: ClassId, decl_at: usize) {
        if !self.is_members(decl_at) {
            return;
        }
        let line = self.lineage(decl_at);
        let stands = line.iter().find_map(|at| {
            let decl = &self.class_decls[*at];
            decl.decl.bases.iter().find_map(|base| match &self.units[decl.unit].module.exprs[*base].kind {
                Ast::Name(name) => Type::named(name).map(|of| (of, decl.unit > 0)),
                _ => None,
            })
        });
        let passes = stands.as_ref().is_some_and(|(_, passes)| *passes);
        let stands = stands.map(|(of, _)| of);
        let decl = &self.class_decls[decl_at];
        let exprs = &self.units[decl.unit].module.exprs;
        let mut found = Members { all: Vec::new(), aliases: Vec::new(), unit: decl.unit, stands, passes };
        for stmt in &decl.decl.body {
            let Written::Assign(targets, value) = &stmt.kind else {
                continue;
            };
            if let [target] = targets.as_slice()
                && let Ast::Name(name) = &exprs[*target].kind
                && !name.starts_with('_')
            {
                let held =
                    if is_auto(exprs, *value) { Held::Known(found.next(name)) } else { known(exprs, *value) };
                found.add(name, held, exprs);
            }
        }
        self.classes.0[large(class.0)].is_shared = true;
        self.infos[large(class.0)].members = Some(Arc::new(found));
    }

    pub(crate) fn passes_for(&self, of: &Type) -> Option<Type> {
        let members = self.members_of(of.class()?)?;
        members.stands.clone().filter(|_| members.passes)
    }

    pub(crate) fn stands_for(&self, of: &Type) -> Option<Type> {
        self.members_of(of.class()?)?.stands.clone()
    }
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn enum_named(&mut self, id: ast::ExprId) -> Option<(ClassId, Arc<Members>)> {
        let Ast::Name(name) = &self.exprs[id].kind else {
            return None;
        };
        let class = self.class_called(name)?;
        self.world.members_of(class).map(|members| (class, members))
    }

    pub(crate) fn class_attribute(
        &mut self,
        of: ast::ExprId,
        name: &Name,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Ast::Name(class) = &self.exprs[of].kind else {
            return Ok(None);
        };
        let Some(id) = self.class_called(class) else {
            let decl = self.class_value(class);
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
        let of = self.world.own_type(id);
        if &**name == "_fields"
            && let Some(names) = self.field_names(&of, span)
        {
            return Ok(Some(names));
        }
        self.fail(Code::UnresolvedAttribute, span, format!("`{class}` has no attribute `{name}`"))
    }

    fn member(&mut self, class: ClassId, at: usize, span: Span) -> ExprId {
        let at = self.literal_int(i64::try_from(at).unwrap_or(0), span);
        self.add(ExprKind::Make(vec![at]), self.world.own_type(class), span)
    }

    fn held_value(&mut self, members: &Members, at: usize, span: Span) -> Checked<ExprId> {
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

    fn value_type(&mut self, members: &Members, span: Span) -> Checked<Type> {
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
            _ => return Ok(None),
        };
        let of = self.of(made);
        let Some(members) = of.class().and_then(|class| self.world.members_of(class)) else {
            return Ok(None);
        };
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

    pub(crate) fn enum_body(&mut self, how: Derive, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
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
        let name = self.world.classes[class].name.clone();
        let name = self.text_literal(&name, span);
        let fails = if how == Derive::Named { "fail_no_name" } else { "fail_no_member" };
        out.push(StmtKind::Expr(self.library(fails, vec![shown, name], span)?));
        Ok(out)
    }

    pub(crate) fn each_member(&mut self, (class, members): (ClassId, Arc<Members>), span: Span) -> Source {
        let (local, start, read) = self.places(span);
        let count = self.literal_int(i64::try_from(members.all.len()).unwrap_or(0), span);
        let more = self.add(ExprKind::Compare(Compare::Less, read, count), Type::Bool, span);
        let test = self.stepped(local, 1, more, span);
        let made = self.add(ExprKind::Make(vec![read]), self.world.own_type(class), span);
        Source::new(vec![start], test, Gives::One(made))
    }

    pub(crate) fn member_count(&mut self, id: ast::ExprId, span: Span) -> Option<ExprId> {
        let (_, members) = self.enum_named(id)?;
        Some(self.literal_int(i64::try_from(members.all.len()).unwrap_or(0), span))
    }

    pub(crate) fn left_over(&mut self, cases: &'a [ast::Case], of: &Type) -> Option<Vec<String>> {
        let members = of.class().and_then(|class| self.world.members_of(class));
        let mut left: Vec<String> = match &members {
            Some(members) => members.all.iter().map(|(name, _)| format!("{of}.{name}")).collect(),
            None if *of == Type::Bool => vec!["True".to_owned(), "False".to_owned()],
            None => return of.class().and_then(|class| self.classes_left(cases, class)),
        };
        let mut waiting: Vec<&ast::Pattern> =
            cases.iter().filter(|case| case.guard.is_none()).map(|case| &case.pattern).collect();
        while let Some(pattern) = waiting.pop() {
            match &pattern.kind {
                PatternKind::Or(all) => waiting.extend(all),
                PatternKind::Capture(_, Some(inner)) => waiting.push(inner),
                PatternKind::Value(id) => {
                    let mut shown = self.world.text(self.scope.unit, *id).to_owned();
                    if let (Some(members), Ast::Attribute(_, name)) = (&members, &self.exprs[*id].kind)
                        && let Some(at) = members.place(name)
                    {
                        shown = format!("{of}.{}", members.all[at].0);
                    }
                    left.retain(|one| *one != shown);
                }
                _ => {}
            }
        }
        Some(left)
    }

    pub(crate) fn missing_member(&mut self, left: &str, span: Span, raises: bool) -> Checked<()> {
        let does = if raises { "raises" } else { "does nothing" };
        let fix = Fix::help(format!("add `case {left}:` that {does} (unsafe fix)"));
        self.fail_with(Code::NonExhaustiveMatch, span, format!("the cases do not cover `{left}`"), fix)
    }
}
