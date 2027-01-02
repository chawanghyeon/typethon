use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Literal, Many, Unary};
use types::{ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    fn told_whole(&self, id: ast::ExprId) -> Option<i64> {
        match resolve::fold(&resolve::Folded { exprs: self.exprs, names: &|_| None, allowed: "" }, id) {
            Ok(Literal::Int(n)) => Some(n),
            _ => None,
        }
    }

    pub(crate) fn expr(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let span = self.exprs[id].span;
        let asking = self.world.asking;
        if self.scope.in_program() && span.in_program() {
            self.world.asking = Some(span);
        }
        let made = self.expr_asked(id, span);
        self.world.asking = asking;
        made
    }

    fn expr_asked(&mut self, id: ast::ExprId, span: Span) -> Checked<ExprId> {
        let wanted = self.wanted.take();
        let wanted = self.any_shape(id, wanted);
        let lends = self.lends_value.take_if(|of| *of == id).is_some();
        let iterates = self.iterates.take_if(|of| *of == id).is_some();
        if let Some(wanted) = &wanted
            && let Some(made) = self.as_value(id, wanted, lends)?
        {
            return Ok(made);
        }
        let made = self.known_expr(id, wanted.as_ref())?;
        self.unpinned(made, iterates, span)
    }

    fn known_expr(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        let exprs = self.exprs;
        let expr = &exprs[id];
        let span = expr.span;
        match &expr.kind {
            Ast::Literal(value) => self.literal(value, span),
            Ast::Lambda(_) => self.lambda_alone(id, wanted, span),
            Ast::Name(name) => self.name_read(id, name, span),
            Ast::Unary(op, of) => self.unary(*op, *of, span),
            Ast::And(values) | Ast::Or(values) => {
                self.wanted = wanted.filter(|_| self.is_display(values[0])).cloned();
                self.either(values, matches!(expr.kind, Ast::And(_)), span)
            }
            Ast::Choice { test, then, other } => self.choice(*test, (*then, *other), wanted, span),
            Ast::Call(call) => self.made_or_called(id, call, wanted),
            Ast::Attribute(of, name) => self.attribute(*of, name, span),
            Ast::Subscript(of, at) => self.subscript(*of, *at, span),
            _ => self.larger(id, wanted),
        }
    }

    fn made_or_called(
        &mut self,
        id: ast::ExprId,
        call: &ast::Call,
        wanted: Option<&Type>,
    ) -> Checked<ExprId> {
        let span = self.exprs[id].span;
        if let Some(made) = self.call_kept(id, span)? {
            return Ok(made);
        }
        if let Some(made) = self.made_alone(id, span)? {
            return Ok(made);
        }
        self.no_changed_object(id, call)?;
        self.call(call, wanted, span)
    }

    fn larger(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        match &exprs[id].kind {
            Ast::Binary(..) if let Some(n) = self.told_whole(id) => Ok(self.literal_int(n, span)),
            Ast::Binary(op, left, right) => self.binary(*op, (*left, *right), wanted, span),
            Ast::Compare(first, rest) => self.comparison(*first, rest, span),
            Ast::Tuple(all) => self.tuple(all, wanted, span),
            Ast::Named(target, value) => self.walrus(*target, *value, span),
            Ast::Text(pieces) => self.f_string(pieces, span),
            Ast::List(_) | Ast::Set(_) | Ast::Dict(_) => self.display(id, wanted),
            Ast::Many { .. } | Ast::YieldFrom(_) | Ast::Yield(_) | Ast::Await(_) => self.repeated(id, wanted),
            Ast::Package(package) => self.package_loaded(package, span),
            Ast::Other(what) => self.unsupported(what, span),
            _ => self.no_written_expr(id, span),
        }
    }

    fn comparison(
        &mut self,
        first: ast::ExprId,
        rest: &[(Compare, ast::ExprId)],
        span: Span,
    ) -> Checked<ExprId> {
        if let Some(made) = self.searched(first, rest, span)? {
            return Ok(made);
        }
        if let Some((made, _)) = self.key_tested(first, rest, span)? {
            return Ok(made);
        }
        if let Some(made) = self.types_compared(first, rest, span)? {
            return Ok(made);
        }
        let first = self.keyed(first)?;
        self.chain(first, rest, span)
    }

    fn repeated(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        let span = self.exprs[id].span;
        match &self.exprs[id].kind {
            Ast::Many { how: Many::Each, .. } => self.unsupported("a generator expression here", span),
            Ast::Many { .. } => self.comprehended(id, wanted),
            Ast::YieldFrom(items) => self.yielded_from(*items, span),
            Ast::Await(of) => self.awaited(*of, span),
            _ => {
                let text = "`yield` is a statement of its own; a generator takes no value sent in";
                self.fail(Code::InvalidGenerator, span, text)
            }
        }
    }

    fn binary(
        &mut self,
        op: Binary,
        sides: (ast::ExprId, ast::ExprId),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        if let (Binary::Mod, Some(text)) = (op, self.literal_text(sides.0)) {
            return self.percent(&text, sides.1, span);
        }
        if let Some(made) = self.of_keys(op, sides, span)? {
            return Ok(made);
        }
        let holds = |of: &&Type| {
            of.class().is_some_and(|class| {
                !self.world.infos[types::syntax::diagnostics::large(class.0)].args.is_empty()
            })
        };
        let is_tuple = wanted.is_some_and(|of| self.world.many_of(of).is_some());
        let takes = op == Binary::Add || op == Binary::Mul && is_tuple;
        let wanted = wanted.filter(|_| takes).filter(holds);
        let left = self.side(sides.0, wanted)?;
        if let Some(made) = self.percent_of(op, left, sides.1, span)? {
            return Ok(made);
        }
        let right = self.side(sides.1, wanted)?;
        self.combined(op, left, right, span)
    }

    fn side(&mut self, side: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        let made = self.expected(side, wanted)?;
        let many = wanted.filter(|wanted| self.world.many_of(wanted).is_some());
        let whole = many.filter(|_| self.world.sides_of(&self.of(made)).is_some());
        Ok(whole.and_then(|many| self.fitted(made, many)).unwrap_or(made))
    }

    fn walrus(&mut self, target: ast::ExprId, value: ast::ExprId, span: Span) -> Checked<ExprId> {
        let Ok(made) = self.value(value) else {
            self.exprs[target].name().into_iter().for_each(|name| self.lose_name(name, span));
            return Err(Failed);
        };
        let out = self.set_made(target, made, value)?;
        let read = self.expr(target)?;
        Ok(self.blocked(out, read, span))
    }

    fn display(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        let ones = |all: &[ast::ExprId]| all.iter().map(|one| vec![*one]).collect::<Vec<_>>();
        match &exprs[id].kind {
            Ast::List(all) => self.listed(Many::List, &ones(all), wanted, span),
            Ast::Set(all) => self.listed(Many::Set, &ones(all), wanted, span),
            Ast::Dict(all) => {
                if let Some(keyed) = self.wanted_keys(wanted) {
                    return self.made_with_keys(&keyed, all, span);
                }
                let row = |(key, value): &(Option<ast::ExprId>, ast::ExprId)| {
                    key.iter().chain([value]).copied().collect()
                };
                self.listed(Many::Dict, &all.iter().map(row).collect::<Vec<_>>(), wanted, span)
            }
            _ => Err(Failed),
        }
    }

    fn tuple(&mut self, all: &[ast::ExprId], wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        if all.iter().any(|id| matches!(self.exprs[*id].kind, Ast::Star(_))) {
            return self.spread_tuple(all, wanted, span);
        }
        let any = wanted.filter(|wanted| self.world.is_any(wanted));
        let any = any.map(|any| vec![any.clone(); all.len()]);
        let parts = any.or_else(|| wanted?.only_tuple(all.len()).map(<[Type]>::to_vec)).unwrap_or_default();
        let mut made = Vec::new();
        for (at, id) in all.iter().enumerate() {
            let part = parts.get(at).filter(|part| !part.is_unknown());
            let one = self.expected(*id, part)?;
            let one = self.has_value(*id, one)?;
            made.push(part.and_then(|part| self.fitted(one, part)).unwrap_or(one));
        }
        let of = Type::Tuple(made.iter().map(|one| self.of(*one)).collect());
        Ok(self.add(ExprKind::Make(made), of, span))
    }

    pub(crate) fn all(
        &mut self,
        ids: &[ast::ExprId],
        mut each: impl FnMut(&mut Self, ast::ExprId) -> Checked<ExprId>,
    ) -> Checked<Vec<ExprId>> {
        let made: Vec<Checked<ExprId>> = ids.iter().map(|id| each(self, *id)).collect();
        made.into_iter().collect()
    }

    fn unary(&mut self, op: Unary, of: ast::ExprId, span: Span) -> Checked<ExprId> {
        if op == Unary::Not {
            let test = self.condition(of)?;
            return Ok(self.add(ExprKind::Unary(Unary::Not, test), Type::Bool, span));
        }
        let made = self.expr(of)?;
        if self.is_package(&self.of(made)) {
            return self.package_unary(op, made, span);
        }
        let is_own = self.method_of(made, "__invert__").is_some();
        let made = if is_own { made } else { self.plain(made)? };
        let kind = self.tree[made].of.clone();
        match (op, &kind) {
            (Unary::Pos, Type::Int | Type::Float) => Ok(made),
            (Unary::Neg, Type::Int | Type::Float) | (Unary::Invert, Type::Int) => {
                Ok(self.add(ExprKind::Unary(op, made), kind, span))
            }
            _ => {
                let name = match op {
                    Unary::Neg => "__neg__",
                    Unary::Pos => "__pos__",
                    _ => "__invert__",
                };
                if let Some(func) = self.method_of(made, name) {
                    return self.send(func, made, Vec::new(), span);
                }
                self.fail(Code::UnsupportedOperator, span, format!("unsupported operand type {kind}"))
            }
        }
    }

    fn either(&mut self, values: &[ast::ExprId], and: bool, span: Span) -> Checked<ExprId> {
        let Some((first, rest)) = values.split_first() else {
            return Err(Failed);
        };
        let wanted = self.wanted.take();
        let (value, (yes, no)) = if self.is_test(*first) {
            self.tested(*first)?
        } else {
            let value = self.expected(*first, wanted.as_ref())?;
            (value, self.known(value))
        };
        if rest.is_empty() {
            return Ok(value);
        }
        let outer = self.narrowed.clone();
        self.narrow(if and { &yes } else { &no });
        self.wanted = Some(self.of(value)).filter(|of| self.world.is_any(of));
        let last = self.either(rest, and, span)?;
        self.back_to(outer);
        self.agree(&[value, last])?;
        let gone = if and { Vec::new() } else { self.only_false(*first, value) };
        self.chosen_side((value, last), (and, &gone), span)
    }

    fn chosen_side(
        &mut self,
        (value, last): (ExprId, ExprId),
        (and, gone): (bool, &[Type]),
        span: Span,
    ) -> Checked<ExprId> {
        if self.of(value) == Type::None && self.held_none(value) {
            return Ok(if and { value } else { self.after_made(value, last, span) });
        }
        if [value, last].iter().all(|side| self.of(*side) == Type::Bool) {
            let kind = if and { ExprKind::And(value, last) } else { ExprKind::Or(value, last) };
            return Ok(self.add(kind, Type::Bool, span));
        }
        let (value, (local, read)) = match self.held_as_lent(value) {
            Some((Type::To(_), raw)) => (raw, self.kept(raw)),
            _ if self.is_lent_place(value) => (value, self.lent(value)),
            _ => (value, self.kept(value)),
        };
        let (choice, joined) = self.one_of(read, last, (and, gone), span)?;
        Ok(self.add(ExprKind::Set(local, value, choice), joined, span))
    }

    fn is_display(&self, id: ast::ExprId) -> bool {
        matches!(self.exprs[id].kind, Ast::List(_) | Ast::Dict(_) | Ast::Set(_) | Ast::Many { .. })
    }

    fn is_test(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::Compare(..) | Ast::Unary(Unary::Not, _) => true,
            Ast::Call(call) => ["isinstance", "bool"].iter().any(|one| self.is_builtin(call.callee, one)),
            _ => false,
        }
    }

    fn one_of(
        &mut self,
        read: ExprId,
        last: ExprId,
        (and, gone): (bool, &[Type]),
        span: Span,
    ) -> Checked<(ExprId, Type)> {
        let left = self.of(read).without(|one| !and && (*one == Type::None || gone.contains(one)));
        let kept = self.seen_as(read, left.clone());
        let joined = self.one_type(&left, &self.of(last), span)?;
        let test = self.truth(read)?;
        let joined = self.joined_sides([kept, last], joined);
        let sides = (self.fitted(kept, &joined).ok_or(Failed)?, self.fitted(last, &joined).ok_or(Failed)?);
        let (then, other) = if and { (sides.1, sides.0) } else { sides };
        let made = self.add(ExprKind::Choice(test, then, other), joined, span);
        Ok((made, self.of(made)))
    }

    fn widens_into(&self, narrow: &Type, wide: &Type) -> bool {
        self.world.fits(narrow, wide)
            || self.world.loosens(narrow, wide)
            || self.is_package(wide) && self.goes_out(narrow)
    }

    pub(crate) fn one_type(&mut self, one: &Type, other: &Type, span: Span) -> Checked<Type> {
        match self.in_common(one, other) {
            Some(of) => Ok(of),
            None => self.no_one_type(one, other, span),
        }
    }

    pub(crate) fn in_common(&mut self, one: &Type, other: &Type) -> Option<Type> {
        for (narrow, wide) in [(one, other), (other, one)] {
            if self.widens_into(narrow, wide) {
                return Some(wide.clone());
            }
        }
        let found = self.common_base(one, other).or_else(|| self.loosest(one, other));
        if let Some(of) = found.or_else(|| self.owned_by_one(one, other)) {
            return Some(of);
        }
        let shared = |of: &Type| self.world.classes.is_shared(of);
        let joins = *one == Type::None || *other == Type::None || (shared(one) && shared(other));
        joins.then(|| Type::union([one.clone(), other.clone()]))
    }

    fn owned_by_one(&mut self, one: &Type, other: &Type) -> Option<Type> {
        let (owned, same) = (self.world.unlent(one), self.world.unlent(other));
        (owned == same && (owned == *one || owned == *other)).then_some(owned)
    }

    pub(crate) fn common_base(&self, one: &Type, other: &Type) -> Option<Type> {
        let (classes, other) = (&self.world.classes, other.class()?);
        let found =
            classes.lines_above(one.class()?).into_iter().find(|class| classes.is_below(other, *class));
        found.map(|class| self.world.type_of(class))
    }

    fn choice(
        &mut self,
        test: ast::ExprId,
        sides: (ast::ExprId, ast::ExprId),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let before = self.world.errors.len();
        let test = self.tested(test);
        let outer = self.narrowed.clone();
        if let Ok((_, known)) = &test {
            self.narrow(&known.0);
        }
        let then = self.expected(sides.0, wanted);
        let mut after = outer.clone();
        after.retain(|spot, kind| self.still(spot, kind));
        self.narrowed = outer;
        if let Ok((_, known)) = &test {
            self.narrow(&known.1);
        }
        let other = self.expected(sides.1, wanted);
        self.back_to(after);
        if self.world.errors.len() == before
            && let Some(known) = self.known_side(&then, &other)
        {
            self.world.lost.get_or_insert(span);
            return Ok(known);
        }
        let ((test, _), then, other) = (test?, then?, other?);
        self.note_empty([(sides.0, then), (sides.1, other)]);
        self.agree(&[then, other])?;
        let joined = match wanted {
            _ if self.of(then) == self.of(other) => self.of(then),
            Some(wanted) if [then, other].iter().all(|one| self.world.fits(&self.told_of(*one), wanted)) => {
                wanted.clone()
            }
            _ => self.one_type(&self.of(then), &self.of(other), span)?,
        };
        let joined = self.joined_sides([then, other], joined);
        let then = self.fitted(then, &joined).ok_or(Failed)?;
        let other = self.fitted(other, &joined).ok_or(Failed)?;
        Ok(self.add(ExprKind::Choice(test, then, other), joined, span))
    }

    fn known_side(&self, then: &Checked<ExprId>, other: &Checked<ExprId>) -> Option<ExprId> {
        let known = |side: &Checked<ExprId>| {
            side.as_ref().ok().copied().filter(|made| {
                let of = self.of(*made);
                !of.is_unknown() && !self.is_open_type(&of)
            })
        };
        match (known(then), known(other)) {
            (Some(one), None) if then.is_err() || other.is_err() => Some(one),
            (None, Some(one)) if then.is_err() || other.is_err() => Some(one),
            _ => None,
        }
    }

    fn chain(&mut self, first: ExprId, rest: &[(Compare, ast::ExprId)], span: Span) -> Checked<ExprId> {
        let Some(((op, right), more)) = rest.split_first() else {
            return Err(Failed);
        };
        let watched = self.watch(first);
        let (is_dict, is_list) = (
            matches!(self.exprs[*right].kind, Ast::Dict(_)),
            matches!(self.exprs[*right].kind, Ast::List(_)),
        );
        let wants = |of: &Type| {
            is_dict && self.world.keyed(of).is_some() || (is_dict || is_list) && self.world.is_any(of)
        };
        self.wanted = Some(self.of(first)).filter(wants);
        let right = self.keyed(*right);
        let is_kept = self.is_kept_since(watched);
        let right = right?;
        if more.is_empty() {
            let made = self.compared(*op, first, right, span)?;
            self.sought = self.sought.take().filter(|_| is_kept);
            return Ok(made);
        }
        let (left_kept, left) = self.lent(first);
        let (right_kept, middle) = self.lent(right);
        let here = self.compared(*op, left, middle, span)?;
        let after = self.chain(middle, more, span)?;
        let (here, after) = (self.truth(here)?, self.truth(after)?);
        let both = self.add(ExprKind::And(here, after), Type::Bool, span);
        let inner = self.add(ExprKind::Set(right_kept, right, both), Type::Bool, span);
        Ok(self.add(ExprKind::Set(left_kept, first, inner), Type::Bool, span))
    }
}
