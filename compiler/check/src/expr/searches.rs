use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Literal, Many};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::kind::narrow::Spot;
use declare::name::names::{Helper, functions, methods};

impl FnCx<'_, '_> {
    pub(crate) fn view(&self, id: ast::ExprId) -> Option<(ast::ExprId, &str)> {
        let Ast::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        let Ast::Attribute(of, name) = &self.exprs[call.callee].kind else {
            return None;
        };
        let is_view = call.args.is_empty() && matches!(&**name, "keys" | "values" | "items");
        is_view.then_some((*of, &**name))
    }

    fn table(&mut self, id: ast::ExprId) -> Checked<Option<ExprId>> {
        let Some((of, "keys")) = self.view(id) else {
            return Ok(None);
        };
        let made = self.expr(of)?;
        Ok(Some(made).filter(|made| !self.held_by(Some(&self.of(*made)), "dict").is_empty()))
    }

    pub(crate) fn keyed(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        match self.table(id)? {
            Some(_) => self.collected(Many::Set, id, None, self.exprs[id].span),
            None => self.expr(id),
        }
    }

    fn by_table(&mut self, name: Helper, made: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let mut args: Vec<Type> = Vec::new();
        for one in &made {
            let of = self.held_by(Some(&self.of(*one)), "dict");
            args.extend(of.into_iter().skip(usize::from(!args.is_empty())));
        }
        let func = self.world.library_for(name, args)?;
        let result = self.result_of(func, span)?;
        Ok(self.add(ExprKind::Call(func, made), result, span))
    }

    fn keys_and_more(
        &mut self,
        op: Binary,
        sides: (ast::ExprId, ast::ExprId),
        span: Span,
    ) -> Checked<ExprId> {
        let (left, right) = (self.keyed(sides.0)?, self.expr(sides.1)?);
        let right = self.thawed(right)?;
        let of = self.held_by(Some(&self.of(right)), "set");
        if op != Binary::BitXor || of.is_empty() {
            return self.combined(op, left, right, span);
        }
        let func = self.world.library_for(functions::SET_XOR, of)?;
        let result = self.result_of(func, span)?;
        Ok(self.add(ExprKind::Call(func, vec![left, right]), result, span))
    }

    pub(super) fn of_keys(
        &mut self,
        op: Binary,
        sides: (ast::ExprId, ast::ExprId),
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let name = match op {
            Binary::BitAnd => functions::KEYS_AND,
            Binary::BitOr => functions::KEYS_OR,
            Binary::BitXor => functions::KEYS_XOR,
            Binary::Sub => functions::KEYS_SUB,
            _ => return Ok(None),
        };
        let (left, right) = (self.table(sides.0)?, self.table(sides.1)?);
        let made = match (left, right) {
            (None, None) => return Ok(None),
            (Some(left), Some(right)) if op == Binary::BitAnd => vec![left, right],
            (Some(table), None) | (None, Some(table)) if op == Binary::BitAnd => {
                let set = self.expr(if left.is_some() { sides.1 } else { sides.0 })?;
                let is_frozen = self.method_of(set, methods::THAWED).is_some();
                let set = self.thawed(set)?;
                let is_frozen = self.literal(&Literal::Bool(is_frozen), span)?;
                return self.by_table(functions::KEYS_AND_SET, vec![table, set, is_frozen], span).map(Some);
            }
            (_, None) => return self.keys_and_more(op, sides, span).map(Some),
            (_, Some(right)) => {
                let left = self.keyed(sides.0)?;
                let left = self.thawed(left)?;
                vec![left, right]
            }
        };
        self.by_table(name, made, span).map(Some)
    }

    fn in_members(&mut self, item: ast::ExprId, of: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        let Ast::Name(name) = &self.exprs[of].kind else {
            return Ok(None);
        };
        let Some(class) = self.class_called(name).filter(|id| self.world.members_of(*id).is_some()) else {
            return Ok(None);
        };
        let made = self.expr(item)?;
        if self.of(made).class() != Some(class) {
            let text = format!("a value that is no `{name}` looked for in `{name}`");
            return self.unsupported(&text, span);
        }
        let found = self.truth_of(true, span);
        Ok(Some(self.after_made(made, found, span)))
    }

    pub(super) fn searched(
        &mut self,
        item: ast::ExprId,
        rest: &[(Compare, ast::ExprId)],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let [(op @ (Compare::In | Compare::NotIn), of)] = rest else {
            return Ok(None);
        };
        let found = if let Ast::Call(call) = &self.exprs[*of].kind
            && self.is_builtin(call.callee, "range")
        {
            let args = call.args.clone();
            self.in_range(item, &args, span)?
        } else if let Some((_, name)) = self.view(*of) {
            let by_values = name == "values";
            match self.in_view(item, *of, by_values, span)? {
                Some(found) => found,
                None => return Ok(None),
            }
        } else if let Some(found) = self.in_members(item, *of, span)? {
            found
        } else {
            return Ok(None);
        };
        Ok(Some(if *op == Compare::In { found } else { self.not(found, span) }))
    }

    fn in_range(&mut self, item: ast::ExprId, args: &[ast::ExprId], span: Span) -> Checked<ExprId> {
        let made = self.expr(item)?;
        let made = self.plain(made)?;
        let (local, read) = self.kept(made);
        let mut before = vec![StmtKind::Set(local, made)];
        let mut ends = Vec::new();
        let watched = self.watch(made);
        let given = self.range_ends(args, span)?;
        let is_kept = self.is_kept_since(watched);
        for end in given {
            let (local, read) = self.kept(end);
            before.push(StmtKind::Set(local, end));
            ends.push(read);
        }
        self.seek(made, &[Type::Int]);
        self.sought = self.sought.take().filter(|_| is_kept);
        let found = self.unless_none(read, &[Type::Int], span, |cx, made| {
            if cx.of(made) != Type::Int {
                return cx.refused("in range(...)", made, span);
            }
            cx.library(functions::RANGE_HOLDS, [vec![made], ends].concat(), span)
        })?;
        Ok(self.blocked(before, found, span))
    }

    fn in_view(
        &mut self,
        item: ast::ExprId,
        of: ast::ExprId,
        by_values: bool,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Some((home, _)) = self.view(of) else {
            return Ok(None);
        };
        let made = self.expr(item)?;
        let table = self.expr(home)?;
        if self.held_by(Some(&self.of(table)), "dict").is_empty() {
            return Ok(None);
        }
        let (local, read) = self.lent(made);
        let starts = self.starts(local, made);
        let of_table = self.held_by(Some(&self.of(table)), "dict");
        let found = if by_values {
            let step = self.steps_over(of, span)?;
            let test = self.same_or_equal(step.only()?, read, span)?;
            self.found_by(step, test, true, span)?
        } else if matches!(self.view(of), Some((_, "keys"))) {
            self.holds(Compare::In, read, table, span)?
        } else {
            let kind = self.of(read);
            let Type::Tuple(sides) = &kind else {
                return Ok(None);
            };
            let [key, value] = &**sides else {
                return Ok(None);
            };
            if *key != of_table[0] || *value != of_table[1] {
                return Ok(None);
            }
            let key = self.add(ExprKind::Field(read, 0), key.clone(), span);
            let value = self.add(ExprKind::Field(read, 1), value.clone(), span);
            let is_there = self.holds(Compare::In, key, table, span)?;
            let stored = self.item_at(table, key, span)?;
            let same = self.same_or_equal(stored, value, span)?;
            self.add(ExprKind::And(is_there, same), Type::Bool, span)
        };
        Ok(Some(self.blocked(vec![starts], found, span)))
    }

    fn may_be_absent(&self, item: ExprId, taken: &[Type]) -> bool {
        let holds_none = |of: &Type| of.members().contains(&Type::None);
        holds_none(&self.of(item)) && !taken.iter().any(holds_none)
    }

    fn unless_none(
        &mut self,
        item: ExprId,
        taken: &[Type],
        span: Span,
        find: impl FnOnce(&mut Self, ExprId) -> Checked<ExprId>,
    ) -> Checked<ExprId> {
        if !self.may_be_absent(item, taken) {
            return find(self, item);
        }
        let of = self.of(item);
        if of == Type::None {
            return self.literal(&Literal::Bool(false), span);
        }
        let some = of.without(|one| *one == Type::None);
        let seen = self.seen_as(item, some.clone());
        let found = find(self, seen)?;
        let is_none = self.is_member(item, vec![Type::None], span);
        let is_some = self.not(is_none, span);
        Ok(self.add(ExprKind::And(is_some, found), Type::Bool, span))
    }

    pub(super) fn watch(&mut self, made: ExprId) -> Option<(Spot, bool)> {
        let spot = self.spot(made)?;
        let is_new = !self.narrowed.contains_key(&spot);
        if is_new {
            self.narrowed.insert(spot.clone(), self.of(made));
        }
        Some((spot, is_new))
    }

    pub(super) fn is_kept_since(&mut self, watched: Option<(Spot, bool)>) -> bool {
        let Some((spot, is_new)) = watched else {
            return false;
        };
        if is_new { self.narrowed.remove(&spot).is_some() } else { self.narrowed.contains_key(&spot) }
    }

    pub(super) fn seek(&mut self, item: ExprId, taken: &[Type]) {
        let is_open = self.may_be_absent(item, taken);
        let some = self.of(item).without(|one| *one == Type::None);
        self.sought = self.spot(item).filter(|_| is_open).map(|spot| (spot, some));
    }

    pub(super) fn held_in(
        &mut self,
        item: ExprId,
        home: ExprId,
        taken: &[Type],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let mut is_known = true;
        let made = self.unless_none(item, taken, span, |cx, item| {
            cx.by_member(home, span, |cx, one| {
                let made = cx.sent_one(one, "__contains__", item, span)?;
                is_known &= made.is_some();
                made.map_or_else(|| cx.literal(&Literal::Bool(false), span), Ok)
            })
        })?;
        Ok(is_known.then_some(made))
    }

    pub(super) fn found_equal(
        &mut self,
        (item, home): (ExprId, ExprId),
        taken: &[Type],
        span: Span,
    ) -> Checked<ExprId> {
        let of = self.of(item);
        let is_home = self.method_of(home, methods::NEXT_SPOT).is_some();
        if taken.iter().any(Type::is_unknown) && !self.world.errors.is_empty() {
            return Err(Failed);
        }
        if !is_home || !taken.first().is_some_and(|one| self.may_equal(&of, one)) {
            let text = format!("cannot look for {of} in {}", self.of(home));
            return self.fail(Code::UnsupportedOperator, span, text);
        }
        let (starts, [item, home]) = self.both_lent(item, home);
        let source = self.object_source(home, span)?;
        let step = self.step_of(source, span);
        let same = self.same_or_equal(item, step.only()?, span)?;
        let found = self.found_by(step, same, true, span)?;
        Ok(self.blocked(starts, found, span))
    }
}
