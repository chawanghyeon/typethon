use types::syntax::diagnostics::{Span, large};
use types::syntax::{Compare, Literal, Name};
use types::{ExprId, ExprKind, LocalId, Stmt, StmtKind, Type};

use crate::Checked;
use crate::context::FnCx;
use declare::class::data::Rule;
use declare::class::keyed::Keyed;
use declare::func::funcs::Derive;
use declare::name::names::functions;

type Parts = Vec<(usize, Option<Name>, Type)>;

pub(crate) fn answered(test: ExprId, answer: ExprId, span: Span) -> StmtKind {
    let then = Stmt { kind: StmtKind::Return(Some(answer)), span };
    StmtKind::If(test, vec![then], Vec::new())
}

impl FnCx<'_, '_> {
    pub(crate) fn derived(&mut self, (how, of): (Derive, Type)) -> Vec<Stmt> {
        let span = self.world.func(self.id).span;
        self.reached = matches!(how, Derive::Show | Derive::Text);
        let made = match how {
            Derive::Equal => self.equal_body(&of, span),
            Derive::Same | Derive::SameWithin(_) => self.same_body(&of, span),
            Derive::Hash => self.hash_body(&of, span),
            Derive::Less => self.less_body(&of, false, span),
            Derive::LessEq => self.less_body(&of, true, span),
            Derive::Show => self.show_body(&of, span),
            Derive::Text => self.text_body(&of, span),
            Derive::Offer => self.offer_body(&of, span),
            Derive::Fits | Derive::Sends | Derive::Reads => self.error_body(how, &of, span),
            Derive::Family => self.family_body(&of, span),
            Derive::Checked => self.checked_body(&of, span),
            Derive::Call => self.never_body(span),
            Derive::Label | Derive::Value | Derive::Named | Derive::Find => self.enum_body(how, &of, span),
            Derive::Part(at) => self.part_body(at, &of, span),
            Derive::Name | Derive::Number | Derive::Front => Ok(self.told_body(&of, how, span)),
        };
        made.unwrap_or_default().into_iter().map(|kind| Stmt { kind, span }).collect()
    }

    fn told_body(&mut self, of: &Type, how: Derive, span: Span) -> Vec<StmtKind> {
        let Some(class) = of.class() else {
            return Vec::new();
        };
        let info = &self.world.infos[large(class.0)];
        let name = match info.calls {
            Some(calls) => self.world.func(calls).name.rsplit('.').next().unwrap_or("").into(),
            None => self.world.python_name(info.decl),
        };
        let told = match how {
            Derive::Name => self.text_literal(&name, span),
            Derive::Front => self.text_literal(&self.front_of(class), span),
            _ => self.literal_int(i64::from(class.0), span),
        };
        vec![StmtKind::Return(Some(told))]
    }

    pub(crate) fn given(&mut self, at: u32, span: Span) -> ExprId {
        let local = LocalId(at);
        let kind = self.locals[large(at)].kind.clone();
        self.add(ExprKind::Local(local), kind, span)
    }

    pub(super) fn parts(&self, of: &Type, keep: fn(&Rule) -> bool) -> Parts {
        match of {
            Type::Tuple(all) => all.iter().enumerate().map(|(at, one)| (at, None, one.clone())).collect(),
            _ => of.class().map_or(Vec::new(), |class| {
                let rules = &self.world.infos[large(class.0)].rules;
                let fields = self.world.classes[class].fields.iter().enumerate();
                fields
                    .filter(|(at, _)| rules.get(*at).is_none_or(keep))
                    .map(|(at, field)| (at, Some(field.name.clone()), field.kind.clone()))
                    .collect()
            }),
        }
    }

    fn text_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let (value, maker) = (self.given(0, span), self.given(1, span));
        let mut out = Vec::new();
        for one in of.members() {
            let is = self.is_member(value, vec![one.clone()], span);
            let kind = if *one == Type::None {
                self.says("None", maker, span)?
            } else {
                let seen = self.seen_as(value, one.clone());
                let text = self.shown_text(seen, span)?;
                StmtKind::Expr(self.puts(maker, text, span)?)
            };
            out.push(StmtKind::If(is, vec![Stmt { kind, span }], Vec::new()));
        }
        Ok(out)
    }

    fn less_body(&mut self, of: &Type, equal: bool, span: Span) -> Checked<Vec<StmtKind>> {
        let (left, right) = (self.given(0, span), self.given(1, span));
        let mut out = Vec::new();
        let home = self.world.order_home(of).map(|home| self.world.classes[home].fields.len());
        for (at, _, kind) in self.parts(of, |rule| rule.compares) {
            if home.is_some_and(|count| at >= count) {
                break;
            }
            let (a, b) = (self.part(left, at, &kind, span), self.part(right, at, &kind, span));
            let less = if equal && self.world.never_ordered(&kind, "__le__") {
                let told = [self.text_literal("<=", span), self.text_literal(&kind.to_string(), span)];
                self.library(functions::NOT_ORDERED, told.to_vec(), span)?
            } else {
                self.compared(if equal { Compare::LessEq } else { Compare::Less }, a, b, span)?
            };
            out.push(self.unless_equal((a, b), less, span)?);
        }
        let last = self.add(ExprKind::Literal(Literal::Bool(equal)), Type::Bool, span);
        out.push(StmtKind::Return(Some(last)));
        Ok(out)
    }

    fn unless_equal(&mut self, (a, b): (ExprId, ExprId), answer: ExprId, span: Span) -> Checked<StmtKind> {
        let equal = self.same_or_equal(a, b, span)?;
        let differs = self.not(equal, span);
        Ok(answered(differs, answer, span))
    }

    pub(super) fn part(&mut self, of: ExprId, at: usize, kind: &Type, span: Span) -> ExprId {
        self.add(ExprKind::Field(of, at), kind.clone(), span)
    }

    fn equal_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let (left, right) = (self.given(0, span), self.given(1, span));
        let mut out = Vec::new();
        if let Type::Union(all) = of {
            for one in all.iter() {
                let is = self.is_member(left, vec![one.clone()], span);
                let same = self.same_member(one, left, right, span)?;
                out.push(answered(is, same, span));
            }
        } else {
            for (at, _, kind) in self.parts(of, |rule| rule.compares) {
                let (a, b) = (self.part(left, at, &kind, span), self.part(right, at, &kind, span));
                let no = self.add(ExprKind::Literal(Literal::Bool(false)), Type::Bool, span);
                out.push(self.unless_equal((a, b), no, span)?);
            }
        }
        let yes = self.add(ExprKind::Literal(Literal::Bool(true)), Type::Bool, span);
        out.push(StmtKind::Return(Some(yes)));
        Ok(out)
    }

    fn same_member(&mut self, one: &Type, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(right);
        let mut whole = self.literal(&Literal::Bool(false), span)?;
        for other in of.members() {
            if !self.may_equal(one, other) {
                continue;
            }
            let mut found = self.is_member(right, vec![other.clone()], span);
            if *one != Type::None {
                let (a, b) = (self.seen_as(left, one.clone()), self.seen_as(right, other.clone()));
                found = self.also_equal(found, a, b)?;
            }
            whole = self.add(ExprKind::Or(whole, found), Type::Bool, span);
        }
        Ok(whole)
    }

    fn hash_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let value = self.given(0, span);
        let mut out = Vec::new();
        if let Type::Union(all) = of {
            for one in all.iter() {
                let is = self.is_member(value, vec![one.clone()], span);
                let seen = self.seen_as(value, one.clone());
                let hash = self.hash(seen, span)?;
                out.push(answered(is, hash, span));
            }
        }
        let mut whole = self.literal_int(2_870_177_450_012_600_261, span);
        let mut count = 0;
        for (at, _, kind) in self.parts(of, |rule| rule.compares) {
            let part = self.part(value, at, &kind, span);
            let hash = self.hash(part, span)?;
            whole = self.library(functions::HASH_MORE, vec![whole, hash], span)?;
            count += 1;
        }
        let count = self.literal_int(count, span);
        let whole = self.library(functions::HASH_DONE, vec![whole, count], span)?;
        out.push(StmtKind::Return(Some(whole)));
        Ok(out)
    }

    fn show_member(&mut self, one: &Type, value: ExprId, maker: ExprId, span: Span) -> Checked<StmtKind> {
        if *one == Type::None {
            return self.says("None", maker, span);
        }
        let seen = self.seen_as(value, one.clone());
        self.shows(seen, maker, span).map(StmtKind::Expr)
    }

    fn show_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let (value, maker) = (self.given(0, span), self.given(1, span));
        if *of == Type::None {
            return Ok(vec![self.says("None", maker, span)?]);
        }
        if let Type::Union(all) = of {
            let mut out = Vec::new();
            for one in all.iter() {
                let is = self.is_member(value, vec![one.clone()], span);
                let kind = self.show_member(one, value, maker, span)?;
                out.push(StmtKind::If(is, vec![Stmt { kind, span }], Vec::new()));
            }
            return Ok(out);
        }
        if of.class().is_some_and(|class| !self.world.is_shown(class)) {
            return self.never_body(span);
        }
        self.show_parts(of, (value, maker), span)
    }

    fn show_parts(
        &mut self,
        of: &Type,
        (value, maker): (ExprId, ExprId),
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        if let Some(func) = self.method_of(value, "__repr__") {
            let text = self.send(func, value, Vec::new(), span)?;
            return Ok(vec![StmtKind::Expr(self.puts(maker, text, span)?)]);
        }
        if let Some(keyed) = self.world.keyed(of) {
            return self.show_keys(&keyed, (value, maker), span);
        }
        let parts = self.parts(of, |rule| rule.shows);
        let name = of.class().map(|class| self.world.classes[class].name.clone()).unwrap_or(Name::from(""));
        let mut out = vec![self.says(&format!("{name}("), maker, span)?];
        let count = parts.len();
        for (number, (at, field, kind)) in parts.into_iter().enumerate() {
            let between = if number > 0 { ", " } else { "" };
            let label = field.map_or(String::new(), |field| format!("{field}="));
            if number > 0 || !label.is_empty() {
                out.push(self.says(&format!("{between}{label}"), maker, span)?);
            }
            let part = self.part(value, at, &kind, span);
            out.push(StmtKind::Expr(self.shows(part, maker, span)?));
        }
        let ends = if count == 1 && matches!(of, Type::Tuple(_)) { ",)" } else { ")" };
        out.push(self.says(ends, maker, span)?);
        Ok(out)
    }

    fn show_keys(
        &mut self,
        keyed: &Keyed,
        (value, maker): (ExprId, ExprId),
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let mut out = vec![self.says("{", maker, span)?];
        let order = self.key_place(value, keyed, 0, span);
        out.extend(self.each_key(order, keyed, span, |cx, at| {
            let order = cx.key_place(value, keyed, 0, span);
            let key = cx.text_literal(&keyed.fields[at].name, span);
            let label = cx.library(functions::KEY_SHOWN, vec![order, key], span)?;
            let label = StmtKind::Expr(cx.puts(maker, label, span)?);
            let part = cx.key_place(value, keyed, at, span);
            let part = cx.seen_as(part, keyed.known(at));
            Ok(vec![label, StmtKind::Expr(cx.shows(part, maker, span)?)])
        })?);
        out.push(self.says("}", maker, span)?);
        Ok(out)
    }

    fn says(&mut self, text: &str, maker: ExprId, span: Span) -> Checked<StmtKind> {
        let text = self.text_literal(text, span);
        self.puts(maker, text, span).map(StmtKind::Expr)
    }
}
