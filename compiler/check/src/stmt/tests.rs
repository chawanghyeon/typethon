use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, Unary};
use types::{Constant, ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::stmt::narrow::{Known, Sides, either};
use crate::{Checked, Failed};
use declare::name::names::functions;

pub(crate) type Tested = (ExprId, Sides);

fn is_never_true(of: &Type) -> bool {
    let is_empty = |one: &Constant| match one {
        Constant::Bool(value) => !value,
        Constant::Int(value) => *value == 0,
        Constant::Str(value) => value.is_empty(),
    };
    *of == Type::None || of.constants().is_some_and(|all| all.iter().all(is_empty))
}

impl FnCx<'_, '_> {
    pub(crate) fn condition(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        self.tested(id).map(|(test, _)| test)
    }

    pub(crate) fn tested(&mut self, id: ast::ExprId) -> Checked<Tested> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        match &exprs[id].kind {
            Ast::And(values) => self.joined_tests(values, true, span),
            Ast::Or(values) => self.joined_tests(values, false, span),
            Ast::Unary(Unary::Not, of) => {
                let (test, (yes, no)) = self.tested(*of)?;
                Ok((self.add(ExprKind::Unary(Unary::Not, test), Type::Bool, span), (no, yes)))
            }
            Ast::Compare(left, rest) => self.compare_tested(id, (*left, rest), span),
            Ast::Call(call) if self.is_builtin(call.callee, "isinstance") => self.class_test(call, span),
            Ast::Call(call) if self.is_builtin(call.callee, "bool") && call.args.len() == 1 => {
                self.tested(call.args[0])
            }
            _ => {
                let made = self.expr(id)?;
                let known = self.known(made);
                Ok((self.truth(made)?, known))
            }
        }
    }

    fn compare_tested(
        &mut self,
        id: ast::ExprId,
        (left, rest): (ast::ExprId, &[(Compare, ast::ExprId)]),
        span: Span,
    ) -> Checked<Tested> {
        match rest {
            [(op @ (Compare::Is | Compare::IsNot), right)] if self.is_none(*right) => {
                self.none_test(left, *op == Compare::Is, span)
            }
            _ if let Some(tested) = self.tested_apart(left, rest, span)? => Ok(tested),
            [(op @ (Compare::In | Compare::NotIn), _)] => {
                let told = self.values_told(left, rest);
                let (made, known) = self.search_test(id, *op == Compare::In)?;
                let known = if told.0.is_empty() && told.1.is_empty() { known } else { told };
                Ok(self.proved((made, known), &[left], *op == Compare::In, span))
            }
            _ => {
                let known = self.values_told(left, rest);
                let made = self.expr(id)?;
                let made = self.truth(made)?;
                match rest {
                    [(op, right)] => {
                        Ok(self.proved((made, known), &[left, *right], *op == Compare::Eq, span))
                    }
                    _ => Ok((made, known)),
                }
            }
        }
    }

    fn tested_apart(
        &mut self,
        left: ast::ExprId,
        rest: &[(Compare, ast::ExprId)],
        span: Span,
    ) -> Checked<Option<Tested>> {
        match self.type_test(left, rest, span)? {
            Some(tested) => Ok(Some(tested)),
            None => self.key_tested(left, rest, span),
        }
    }

    fn proved(&mut self, tested: Tested, sides: &[ast::ExprId], is_same: bool, span: Span) -> Tested {
        let (test, known) = tested;
        let told = if is_same { known.0.first() } else { known.1.first() }.cloned();
        let Some((spot, kind)) = told else {
            return (test, known);
        };
        let errors = self.world.errors.len();
        let read = sides.iter().find_map(|id| {
            let made = self.expr(*id).ok()?;
            (self.tested_spot(made).as_ref() == Some(&spot)).then_some(made)
        });
        self.world.errors.truncate(errors);
        let Some(read) = read.filter(|read| matches!(self.of(*read), Type::Union(_))) else {
            return (test, known);
        };
        let members: Vec<Type> = kind.members().iter().map(|one| one.plain().clone()).collect();
        let is = self.is_member(read, members, span);
        let whole = if is_same {
            ExprKind::And(test, is)
        } else {
            let other = self.not(is, span);
            ExprKind::Or(test, other)
        };
        (self.add(whole, Type::Bool, span), known)
    }

    fn values_told(&mut self, left: ast::ExprId, rest: &[(Compare, ast::ExprId)]) -> Sides {
        match rest {
            [(op @ (Compare::Eq | Compare::NotEq | Compare::In | Compare::NotIn), right)] => {
                self.value_test(left, *op, *right).unwrap_or_default()
            }
            _ => Sides::default(),
        }
    }

    fn search_test(&mut self, id: ast::ExprId, is_in: bool) -> Checked<Tested> {
        self.sought = None;
        let made = self.expr(id)?;
        let known: Known = self.sought.take().into_iter().collect();
        Ok((made, if is_in { (known, Known::new()) } else { (Known::new(), known) }))
    }

    fn joined_tests(&mut self, values: &[ast::ExprId], and: bool, span: Span) -> Checked<Tested> {
        let Some((first, rest)) = values.split_first() else {
            return Err(Failed);
        };
        let left = self.tested(*first);
        if rest.is_empty() {
            return left;
        }
        let mut outer = self.narrowed.clone();
        if let Ok((_, (yes, no))) = &left {
            self.narrow(if and { yes } else { no });
        }
        let right = self.joined_tests(rest, and, span);
        outer.retain(|spot, kind| self.still(spot, kind));
        let ((left, (mut yes, mut no)), (right, (then, other))) = (left?, right?);
        if and { &mut yes } else { &mut no }.retain(|(spot, kind)| self.still(spot, kind));
        self.narrowed = outer;
        let whole = if and { ExprKind::And(left, right) } else { ExprKind::Or(left, right) };
        let all = |one: Known, more: Known| one.into_iter().chain(more).collect::<Known>();
        let known =
            if and { (all(yes, then), either(no, &other)) } else { (either(yes, &then), all(no, other)) };
        Ok((self.add(whole, Type::Bool, span), known))
    }

    pub(crate) fn is_none(&self, id: ast::ExprId) -> bool {
        matches!(self.exprs[id].kind, Ast::Literal(Literal::None))
    }

    pub(crate) fn known(&self, made: ExprId) -> Sides {
        let of = &self.tree[made].of;
        match self.tested_spot(made) {
            Some(spot) if of.members().iter().any(is_never_true) && matches!(of, Type::Union(_)) => {
                (vec![(spot, of.without(is_never_true))], Known::new())
            }
            _ => Sides::default(),
        }
    }

    pub(crate) fn held_none(&self, made: ExprId) -> bool {
        match &self.tree[made].kind {
            ExprKind::Member(of) | ExprKind::Copy(of) => {
                self.of(*of).members().contains(&Type::None) || self.held_none(*of)
            }
            _ => false,
        }
    }

    fn fail_none_test<T>(&mut self, id: ast::ExprId, text: String, answer: bool) -> Checked<T> {
        let asked = self.asked_in(id);
        let fix = self.without_test(asked, answer, true);
        self.fail_with(Code::OptionalValue, self.exprs[asked].span, text, fix)
    }

    fn told_none(&self, made: ExprId) -> Option<bool> {
        let of = self.of(made);
        let may_be = of.members().contains(&Type::None) || self.held_none(made);
        (!self.scope.in_program() && (of == Type::None || !may_be)).then_some(of == Type::None)
    }

    fn is_put(&self, made: ExprId) -> bool {
        self.spot(made).is_some_and(|spot| self.put.contains(&spot))
    }

    fn none_test(&mut self, id: ast::ExprId, is: bool, span: Span) -> Checked<Tested> {
        let made = self.expr(id)?;
        let made = self.any_behind(made);
        let made = self.opened_any(made);
        let of = self.of(made);
        if let Some(answer) = self.told_none(made) {
            return Ok((self.truth_of(is == answer, span), Sides::default()));
        }
        if !of.members().contains(&Type::None) {
            if self.held_none(made) {
                let test = self.is_member(made, vec![Type::None], span);
                let test = if is { test } else { self.not(test, span) };
                return Ok((test, Sides::default()));
            }
            let text = format!("this value is {of} and never None");
            return self.fail_none_test(id, text, !is);
        }
        if of == Type::None && !self.held_none(made) && !self.is_put(made) {
            return self.fail_none_test(id, "this value is always None".to_owned(), is);
        }
        let test = self.is_member(made, vec![Type::None], span);
        let known = match self.tested_spot(made) {
            Some(spot) => {
                let some = of.without(|one| *one == Type::None);
                (vec![(spot.clone(), Type::None)], vec![(spot, some)])
            }
            None => Sides::default(),
        };
        if is {
            return Ok((test, known));
        }
        Ok((self.not(test, span), (known.1, known.0)))
    }

    pub(crate) fn is_member(&mut self, made: ExprId, members: Vec<Type>, span: Span) -> ExprId {
        let made = match self.tree[made].kind {
            ExprKind::Member(whole) if matches!(self.tree[whole].of, Type::Union(_)) => whole,
            _ => self.opened_any(made),
        };
        if matches!(self.tree[made].of, Type::Union(_)) {
            return self.add(ExprKind::Is(made, members), Type::Bool, span);
        }
        let holds = members.contains(&self.tree[made].of);
        let told = self.add(ExprKind::Literal(Literal::Bool(holds)), Type::Bool, span);
        self.after_made(made, told, span)
    }

    pub(crate) fn each_class(&self, id: ast::ExprId) -> Vec<ast::ExprId> {
        match &self.exprs[id].kind {
            Ast::Tuple(all) => all.iter().flat_map(|one| self.each_class(*one)).collect(),
            Ast::Binary(ast::Binary::BitOr, a, b) => [self.each_class(*a), self.each_class(*b)].concat(),
            _ => self.second_name(id).map_or_else(|| vec![id], |of| self.each_class(of)),
        }
    }

    pub(super) fn second_name(&self, id: ast::ExprId) -> Option<ast::ExprId> {
        let Ast::Name(name) = &self.exprs[id].kind else {
            return None;
        };
        match self.world.bound(self.scope.unit, name) {
            Some((unit, Bound::Alias(of))) if unit == self.scope.unit && !self.names.contains_key(name) => {
                Some(of)
            }
            _ => None,
        }
    }

    pub(crate) fn class_test(&mut self, call: &ast::Call, span: Span) -> Checked<Tested> {
        let [value, class] = call.args[..] else {
            return self.fail(Code::InvalidArguments, span, "`isinstance` takes a value and a class");
        };
        let made = self.expr(value)?;
        let made = self.any_behind(made);
        let written = self.each_class(class);
        let mut wanted = Vec::new();
        let of = self.of(made);
        for id in written {
            wanted.extend(self.classes_tested(id, &of)?);
        }
        self.one_answer((call.callee, value), made, (&wanted, false, false))?;
        self.class_tested(made, &wanted, span)
    }

    pub(crate) fn classes_tested(&mut self, id: ast::ExprId, of: &Type) -> Checked<Vec<Type>> {
        if let Some(decl) = self.class_at(id).filter(|decl| self.world.is_protocol(*decl)) {
            let name = self.world.class_decls[decl].decl.name.clone();
            let text = format!(
                "`{name}` is a protocol, which has no objects of its own: `isinstance` and `match` test a class"
            );
            let fix = Fix::help(
                "test the classes that fit it, or give the protocol a method that tells them apart",
            );
            return self.fail_with(Code::InvalidTypeForm, self.exprs[id].span, text, fix);
        }
        if let Some(name) = self.abstract_named(id) {
            return self.abstract_tested(&name, of);
        }
        let decl = self.class_at(id).filter(|decl| !self.world.class_vars(*decl).is_empty());
        let Some(decl) = decl else {
            return declare::kind::kinds::annotated(self.world, &self.scope.clone(), id).map(|one| vec![one]);
        };
        let name = self.world.class_decls[decl].decl.name.clone();
        let is_it = |one: &&Type| {
            let class = declare::func::lent::inside(one).class();
            class.is_some_and(|class| self.world.infos[large(class.0)].decl == decl)
                || (&*name == "tuple" && matches!(one, Type::Tuple(_)))
        };
        let members: Vec<Type> = of.members().iter().filter(is_it).cloned().collect();
        if members.is_empty() && ["list", "dict", "tuple"].contains(&&*name) {
            return self.world.holds_any(&name).map(|one| vec![one]);
        }
        if members.is_empty() && self.world.class_decls[decl].in_program() {
            return Ok(of.members().iter().filter_map(|one| self.world.class_below(decl, one)).collect());
        }
        Ok(members)
    }

    pub(super) fn class_tested(&mut self, made: ExprId, wanted: &[Type], span: Span) -> Checked<Tested> {
        let of = self.of(made);
        if self.world.is_any(&of) {
            return self.any_tested(made, wanted, span);
        }
        let matching = |one: &Type| self.world.is_wholly(one, wanted);
        let above = self.members_above(&of, wanted);
        if !above.is_empty() {
            return self.member_below(made, (&above, wanted), span);
        }
        if of.members().iter().any(matching) || matches!(of, Type::Union(_)) {
            let members: Vec<Type> = of.members().iter().filter(|one| matching(one)).cloned().collect();
            let known = match self.tested_spot(made) {
                Some(spot) => {
                    (vec![(spot.clone(), Type::union(members.clone()))], vec![(spot, of.without(matching))])
                }
                None => Sides::default(),
            };
            return Ok((self.is_member(made, members, span), known));
        }
        self.subclass_test(made, wanted, span)
    }

    fn members_above(&self, of: &Type, wanted: &[Type]) -> Vec<Type> {
        let is_above = |one: &&Type| {
            one.class().is_some()
                && !self.world.is_wholly(one, wanted)
                && wanted.iter().any(|class| self.world.fits(class, one))
        };
        let all = if matches!(of, Type::Union(_)) { of.members() } else { &[] };
        all.iter().filter(is_above).cloned().collect()
    }

    fn member_below(
        &mut self,
        made: ExprId,
        (above, wanted): (&[Type], &[Type]),
        span: Span,
    ) -> Checked<Tested> {
        let of = self.of(made);
        let whole = of.members().iter().filter(|one| self.world.is_wholly(one, wanted)).cloned().collect();
        let (local, read) = self.read_once(made);
        let is_whole = self.is_member(read, whole, span);
        let above: Vec<&Type> = above.iter().collect();
        let below = self.any_member(read, &above, span, |cx, _, _, seen| {
            cx.subclass_test(seen, wanted, span).map(|(test, _)| test)
        })?;
        let test = self.add(ExprKind::Or(is_whole, below), Type::Bool, span);
        let known = match (self.tested_spot(made), wanted) {
            (Some(spot), [only]) => (vec![(spot, only.clone())], Known::new()),
            (Some(spot), _) => {
                (Known::new(), vec![(spot, of.without(|one| self.world.is_wholly(one, wanted)))])
            }
            _ => Sides::default(),
        };
        Ok((self.with_read(local, made, test), known))
    }

    fn subclass_test(&mut self, made: ExprId, wanted: &[Type], span: Span) -> Checked<Tested> {
        let of = self.of(made);
        let below: Vec<Type> =
            wanted.iter().filter(|one| self.world.may_turn_out(one, &of)).cloned().collect();
        let (local, read) = self.read_once(made);
        let mut test = None;
        for class in below.iter().filter_map(Type::class) {
            let one = self.add(ExprKind::IsClass(read, class), Type::Bool, span);
            test = Some(match test {
                Some(before) => self.add(ExprKind::Or(before, one), Type::Bool, span),
                None => one,
            });
        }
        let is_told = !self.scope.in_program() || self.told_by_store(made, wanted);
        if test.is_none() && (is_told || self.is_error(&of)?) {
            return Ok((self.truth_of(false, span), Sides::default()));
        }
        let Some(test) = test else {
            let text = format!("a {of} is never one of these, so the test has one answer");
            return self.fail(Code::ImplicitTruthiness, span, text);
        };
        let known = match (self.tested_spot(made), below.as_slice()) {
            (Some(spot), [only]) => (vec![(spot, only.clone())], Known::new()),
            _ => Sides::default(),
        };
        Ok((self.with_read(local, made, test), known))
    }

    fn text_truth(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let long = self.library(functions::RAW_TEXT_BYTES, vec![made], span)?;
        let zero = self.literal_int(0, span);
        Ok(self.add(ExprKind::Compare(Compare::NotEq, long, zero), Type::Bool, span))
    }

    fn standing_truth(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        if self.world.stands_for(&self.of(made)).is_none() {
            return self.object_truth(made, span);
        }
        let value = self.plain(made)?;
        self.truth(value)
    }

    pub(crate) fn truth(&mut self, made: ExprId) -> Checked<ExprId> {
        let (of, span) = (self.of(made), self.tree[made].span);
        let zero = match &of {
            Type::Bool => return Ok(made),
            Type::Int => Literal::Int(0),
            Type::Float => Literal::Float(0.0),
            Type::Str => return self.text_truth(made, span),
            Type::Union(all) => return self.union_truth(made, all, span),
            Type::None if self.held_none(made) => return Ok(self.truth_of(false, span)),
            Type::None | Type::Never | Type::Unknown => {
                let text = "this value is always None, so the test has one answer";
                return self.fail(Code::ImplicitTruthiness, span, text);
            }
            _ => return self.standing_truth(made, span),
        };
        let zero = self.literal(&zero, span)?;
        Ok(self.add(ExprKind::Compare(Compare::NotEq, made, zero), Type::Bool, span))
    }

    fn union_truth(&mut self, made: ExprId, all: &[Type], span: Span) -> Checked<ExprId> {
        let (local, read) = self.read_once(made);
        let all: Vec<&Type> = all.iter().filter(|one| **one != Type::None).collect();
        let whole =
            self.any_member(
                read,
                &all,
                span,
                |cx, one, is, seen| {
                    if cx.may_be_false(one) { cx.truth(seen) } else { Ok(is) }
                },
            )?;
        Ok(self.with_read(local, made, whole))
    }

    pub(crate) fn any_member(
        &mut self,
        read: ExprId,
        all: &[&Type],
        span: Span,
        holds: impl Fn(&mut Self, &Type, ExprId, ExprId) -> Checked<ExprId>,
    ) -> Checked<ExprId> {
        let mut whole = self.add(ExprKind::Literal(Literal::Bool(false)), Type::Bool, span);
        for one in all {
            let is = self.is_member(read, vec![(*one).clone()], span);
            let seen = self.seen_as(read, (*one).clone());
            let holds = holds(self, one, is, seen)?;
            let both = self.add(ExprKind::And(is, holds), Type::Bool, span);
            whole = self.add(ExprKind::Or(whole, both), Type::Bool, span);
        }
        Ok(whole)
    }

    fn may_be_false(&mut self, of: &Type) -> bool {
        if self.world.stands_for(of).is_some() {
            return true;
        }
        match of.class() {
            Some(class) => {
                ["__bool__", "__len__"].iter().any(|name| self.world.method(class, name).is_some())
            }
            None => !matches!(of, Type::Tuple(_) | Type::Func(_)),
        }
    }

    fn object_truth(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        if let Type::Tuple(all) = &of {
            return Ok(self.add(ExprKind::Literal(Literal::Bool(!all.is_empty())), Type::Bool, span));
        }
        if let Some(count) = self.key_told(made, functions::KEY_COUNT, span)? {
            return self.truth(count);
        }
        if let Some(class) = of.class() {
            if let Some(func) = self.world.method(class, "__bool__") {
                return self.send(func, made, Vec::new(), span);
            }
            if let Some(func) = self.world.method(class, "__len__") {
                let long = self.send(func, made, Vec::new(), span)?;
                return self.truth(long);
            }
        }
        let text = format!("a {of} is always true, so the test has one answer");
        self.fail(Code::ImplicitTruthiness, span, text)
    }
}
