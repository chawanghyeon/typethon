use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Literal, Many};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::stmt::sources::Source;
use crate::{Checked, Failed};
use declare::name::names::{classes, functions, methods};

pub(crate) fn least(count: usize, star: Option<usize>) -> Checked<i64> {
    Ok(i64::try_from(count).map_err(|_| Failed)? - i64::from(star.is_some()))
}

impl FnCx<'_, '_> {
    fn star(&mut self, targets: &[ast::ExprId], span: Span) -> Checked<Option<usize>> {
        let is_star = |id: &ast::ExprId| matches!(self.exprs[*id].kind, Ast::Star(_));
        let mut stars = targets.iter().enumerate().filter(|(_, id)| is_star(id)).map(|(at, _)| at);
        match (stars.next(), stars.next()) {
            (first, None) => Ok(first),
            _ => self.fail(Code::InvalidSyntax, span, "multiple starred expressions in assignment"),
        }
    }

    pub(super) fn taken_apart(
        &mut self,
        targets: &[ast::ExprId],
        made: ExprId,
        written: ast::ExprId,
    ) -> Checked<Vec<StmtKind>> {
        let span = self.exprs[written].span;
        let first = targets.first().map_or(span, |first| self.exprs[*first].span);
        let whole = if first.file == span.file && first.start < span.start {
            Span { start: first.start, ..span }
        } else {
            span
        };
        let star = self.star(targets, span)?;
        let mut out = Vec::new();
        let parts = match self.world.sides_of(&self.of(made)) {
            Some(all) => self.tuple_parts((targets.len(), star), (made, &all), &mut out, whole)?,
            _ => self.list_parts((targets.len(), star), made, &mut out, span)?,
        };
        for (target, part) in targets.iter().zip(parts) {
            let target = match self.exprs[*target].kind {
                Ast::Star(inner) => inner,
                _ => *target,
            };
            let before = self.world.errors.len();
            let set = self.set_made(target, part, written);
            let (from, to) = (self.exprs[written].span, self.exprs[target].span);
            let moved = self.world.errors[before..].iter_mut().filter(|error| error.span == from);
            moved.for_each(|error| error.span = to);
            out.extend(set?);
        }
        Ok(out)
    }

    pub(super) fn takes_pairs(
        &mut self,
        target: ast::ExprId,
        made: ExprId,
        from: ast::ExprId,
    ) -> Checked<()> {
        let ExprKind::Call(_, args) = &self.tree[made].kind else { return Ok(()) };
        let home = args.first().map(|of| self.of(*of));
        let home = home.filter(|of| self.world.args_as(of, classes::DICT).is_some());
        let (Ast::Tuple(_), Some(of)) = (&self.exprs[target].kind, home) else { return Ok(()) };
        if self.of(made) != Type::Str {
            return Ok(());
        }
        let span = self.exprs[from].span;
        let what = "can only unpack a list or set of tuples, a list of lists, `items()` or `enumerate(...)`";
        let help =
            format!("loop over its keys and values: `{}.items()`", self.world.text(self.scope.unit, from));
        let edit = Edit { span: span.at_end(), text: ".items()".to_owned() };
        let fix = Fix::unsafe_one(help, vec![edit]);
        self.fail_with(Code::InvalidLoop, span, format!("{what}, got {of}"), fix)
    }

    fn tuple_parts(
        &mut self,
        (count, star): (usize, Option<usize>),
        (made, all): (ExprId, &[Type]),
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<Vec<ExprId>> {
        let Some(star) = star.filter(|_| all.len() + 1 >= count) else {
            let text = format!("cannot unpack {} into {count} targets", self.of(made));
            return self.fail(Code::InvalidAssignment, span, text);
        };
        let (local, read) = self.lent(made);
        out.push(self.starts(local, made));
        self.around_star((count, star), (read, all), span)
    }

    pub(crate) fn around_star(
        &mut self,
        (count, star): (usize, usize),
        (read, all): (ExprId, &[Type]),
        span: Span,
    ) -> Checked<Vec<ExprId>> {
        let mut items = self.fields_of(read, all, span);
        let end = star + 1 + all.len() - count;
        let steps = items[star..end].iter().map(|one| Step::of(*one)).collect();
        let middle = self.filled(Many::List, steps, Vec::new(), span)?;
        items.splice(star..end, [middle]);
        Ok(items)
    }

    fn list_parts(
        &mut self,
        (count, star): (usize, Option<usize>),
        made: ExprId,
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<Vec<ExprId>> {
        let is_fixed = star.is_some()
            && (self.world.many_of(&self.of(made)).is_some() || self.method_of(made, "__slice__").is_none());
        let list = match self.method_of(made, methods::AT_SPOT) {
            Some(_) if !is_fixed => made,
            _ => {
                let mut source = self.object_source(made, span)?;
                if star.is_none() {
                    self.stops_after(&mut source, count, span)?;
                }
                let step = self.step_of(source, span);
                self.gathered(Many::List, step, None, span)?
            }
        };
        let (local, read) = self.lent(list);
        out.push(self.starts(local, list));
        let long = self.part_of(read, "__len__", Vec::new(), span)?;
        let least = least(count, star)?;
        let wanted = self.literal_int(least, span);
        let more = self.add(ExprKind::Literal(Literal::Bool(star.is_some())), Type::Bool, span);
        out.push(StmtKind::Expr(self.library(functions::FAIL_UNPACK, vec![long, wanted, more], span)?));
        self.items_apart((count, star), (read, long), span)
    }

    pub(crate) fn items_apart(
        &mut self,
        (count, star): (usize, Option<usize>),
        (read, long): (ExprId, ExprId),
        span: Span,
    ) -> Checked<Vec<ExprId>> {
        let least = least(count, star)?;
        let mut parts = Vec::new();
        for (at, number) in (0..count).zip(0..) {
            if star == Some(at) {
                let start = self.literal_int(number, span);
                let stop = self.counted_back(long, least - number, span)?;
                let whole = Type::union([Type::Int, Type::None]);
                let none = self.literal(&Literal::None, span)?;
                let ends = [start, stop, none].map(|end| self.fitted(end, &whole));
                let ends: Vec<ExprId> = ends.into_iter().flatten().collect();
                parts.push(self.part_of(read, "__slice__", ends, span)?);
                continue;
            }
            let is_after = star.is_some_and(|star| at > star);
            let at = if is_after {
                self.counted_back(long, least - number + 1, span)?
            } else {
                self.literal_int(number, span)
            };
            parts.push(self.part_of(read, methods::AT_SPOT, vec![at], span)?);
        }
        Ok(parts)
    }

    pub(crate) fn stops_after(&mut self, source: &mut Source, count: usize, span: Span) -> Checked<()> {
        let (taken, start) = self.counter_from(0, span);
        source.before.push(start);
        let most = i64::try_from(count).map_err(|_| Failed)?;
        let (most, read) = (self.literal_int(most, span), self.add(ExprKind::Local(taken), Type::Int, span));
        let more = self.add(ExprKind::Compare(Compare::LessEq, read, most), Type::Bool, span);
        let test = self.stepped(taken, 1, source.test, span);
        source.test = self.add(ExprKind::And(more, test), Type::Bool, span);
        Ok(())
    }

    fn counted_back(&mut self, long: ExprId, back: i64, span: Span) -> Checked<ExprId> {
        let back = self.literal_int(back, span);
        self.combined(Binary::Sub, long, back, span)
    }

    pub(crate) fn fields_of(&mut self, read: ExprId, all: &[Type], span: Span) -> Vec<ExprId> {
        let fields = all.iter().enumerate();
        fields.map(|(at, kind)| self.add(ExprKind::Field(read, at), kind.clone(), span)).collect()
    }

    fn stays_while(&self, text: ExprId, by: ast::ExprId) -> bool {
        if let ExprKind::Local(local) = self.tree[text].kind {
            return !self.changed_inside.contains(&self.locals[large(local.0)].name);
        }
        let mut stays = true;
        declare::read::flow::walk(self.exprs, by, &mut |id| {
            stays &= match &self.exprs[id].kind {
                Ast::Name(name) => self.names.get(name).is_some_and(|local| {
                    self.locals[large(local.0)].kind.is_register()
                        || self.locals[large(local.0)].kind == Type::Str
                }),
                Ast::Literal(_) | Ast::Text(_) | Ast::Binary(..) => true,
                _ => false,
            };
        });
        stays
    }

    pub(crate) fn changed_by(
        &mut self,
        op: Binary,
        (read, by): (ExprId, ast::ExprId),
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let of = self.of(read);
        if op != Binary::Add || of != Type::Str || !self.stays_while(read, by) {
            let is_copied = self.runs(by) && of.is_register();
            let left = if is_copied { self.add(ExprKind::Copy(read), of, span) } else { read };
            return self.updated(op, (left, by), out, span);
        }
        let more = self.expr(by)?;
        if self.of(more) != Type::Str {
            return self.combined(op, read, more, span).map(Some);
        }
        let more = if self.is_new(more) { more } else { self.add(ExprKind::Copy(more), Type::Str, span) };
        out.push(StmtKind::Expr(self.library(functions::STR_EXTEND, vec![read, more], span)?));
        Ok(None)
    }

    pub(crate) fn updated(
        &mut self,
        op: Binary,
        (left, by): (ExprId, ast::ExprId),
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let right = self.expr(by)?;
        if self.is_package(&self.of(left)) {
            return self.package_combined((op, true), (left, right), span).map(Some);
        }
        let right = if op == Binary::Add { self.added_items(left, right, span)? } else { right };
        if let Some(done) = self.changed_in_place(op, left, right, span)? {
            out.push(StmtKind::Expr(done));
            return Ok(None);
        }
        self.combined(op, left, right, span).map(Some)
    }

    fn added_items(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(right);
        let is_other = self.world.args_as(&of, classes::LIST).is_none();
        let is_other = is_other && !self.is_package(&of) && !self.world.is_any(&of) && !of.is_unknown();
        let (left, decl) = (self.of(left), self.world.library_class(classes::LIST));
        let is_list = left.class().is_some_and(|class| Some(self.world.infos[large(class.0)].decl) == decl);
        if !is_other || !is_list {
            return Ok(right);
        }
        let source = self.object_source(right, span)?;
        let step = self.step_of(source, span);
        self.gathered(ast::Many::List, step, Some(&left), span)
    }

    pub(super) fn steady(&mut self, place: ExprId, span: Span) -> (ExprId, Vec<StmtKind>) {
        let (of, at) = match self.tree[place].kind {
            ExprKind::Field(of, at) if self.spot(of).is_none() => (of, at),
            _ => return (place, Vec::new()),
        };
        let (local, read) = self.lent(of);
        let kind = self.of(place);
        (self.add(ExprKind::Field(read, at), kind, span), vec![self.starts(local, of)])
    }

    pub(crate) fn part_of(
        &mut self,
        of: ExprId,
        name: &str,
        args: Vec<ExprId>,
        span: Span,
    ) -> Checked<ExprId> {
        let func = self.method_of(of, name).ok_or(Failed)?;
        self.send(func, of, args, span)
    }

    pub(super) fn item_changed(
        &mut self,
        (of, at): (ast::ExprId, ast::ExprId),
        op: Binary,
        by: ast::ExprId,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let held = self.expr(of)?;
        match self.key_changed((held, at), (op, by), span)? {
            Some(out) => Ok(out),
            None => self.item_of_changed((held, at), op, by, span),
        }
    }

    fn key_read_for(&mut self, held: ExprId, at: ast::ExprId) -> Checked<ExprId> {
        let func = self.method_of(held, "__getitem__");
        let params = func.and_then(|func| self.world.func(func).params.clone());
        let wanted = params.and_then(|params| Some(params.get(1)?.kind.clone()));
        let index = self.expected(at, wanted.as_ref())?;
        let is_pair = matches!(self.of(index), Type::Tuple(_));
        let fitted = wanted.filter(|_| is_pair).and_then(|wanted| self.fitted(index, &wanted));
        Ok(fitted.unwrap_or(index))
    }

    fn item_of_changed(
        &mut self,
        (held, at): (ExprId, ast::ExprId),
        op: Binary,
        by: ast::ExprId,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        self.told_by_read(held, at)?;
        self.changes_by(held, "__setitem__", span)?;
        let mut out = Vec::new();
        let held = self.key_kept(held, &mut out);
        let mut index = self.key_read_for(held, at)?;
        if !matches!(self.tree[index].kind, ExprKind::Literal(_)) {
            let (local, read) = self.kept(index);
            out.push(StmtKind::Set(local, index));
            index = read;
        }
        let Some(mut item) = self.sent_one(held, "__getitem__", index, span)? else {
            if self.world.sides_of(&self.of(held)).is_some() {
                return self.no_item_set(&self.of(held), span, span);
            }
            return self.no_item_read(&self.of(held), index, span);
        };
        let of = self.of(item);
        if of.is_register() && !self.runs(by) && self.is_stored_in(held, item) {
            self.changes_from(held, span)?;
            return self.number_changed(item, (op, by), out, span);
        }
        if self.runs(by) && self.world.classes.is_shared(&of) {
            let (local, read) = self.kept(item);
            out.push(StmtKind::Set(local, item));
            item = read;
        }
        let Some(made) = self.updated(op, (item, by), &mut out, span)? else {
            return Ok(out);
        };
        self.put_back((held, index), (&of, made), &mut out, span)?;
        Ok(out)
    }

    fn number_changed(
        &mut self,
        item: ExprId,
        (op, by): (Binary, ast::ExprId),
        mut out: Vec<StmtKind>,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let of = self.of(item);
        let (local, read) = self.kept(item);
        self.locals[large(local.0)].hold = types::Hold::Ref;
        out.push(StmtKind::Refer(local, item));
        let made = self.updated(op, (read, by), &mut out, span)?;
        let Some(made) = made.filter(|made| self.of(*made) == of) else {
            return self.retyped(&of, made, span);
        };
        out.push(StmtKind::Store(read, made));
        Ok(out)
    }

    fn put_back(
        &mut self,
        (held, index): (ExprId, ExprId),
        (of, made): (&Type, ExprId),
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<()> {
        let (local, value) = self.kept(made);
        out.push(StmtKind::Set(local, made));
        let func = self.method_of(held, "__setitem__");
        let params = func.and_then(|func| self.world.func(func).params.clone());
        let wanted = params.and_then(|params| params.get(2).map(|param| param.kind.clone()));
        let (Some(func), Some(wanted)) = (func, wanted) else {
            return self.no_item_set(&self.of(held), span, span);
        };
        let Some(value) = self.fitted(value, &wanted) else {
            return self.retyped(of, Some(made), span);
        };
        out.push(StmtKind::Expr(self.send(func, held, vec![index, value], span)?));
        self.changed(held);
        Ok(())
    }

    fn retyped<T>(&mut self, of: &Type, made: Option<ExprId>, span: Span) -> Checked<T> {
        let made = made.map_or(Type::None, |made| self.of(made));
        self.fail(Code::InvalidAssignment, span, format!("this would change the type from {of} to {made}"))
    }

    fn is_stored_in(&self, held: ExprId, item: ExprId) -> bool {
        let class = self.of(held).class().map(|class| &self.world.classes[class].name);
        let is_plain = class.is_some_and(|name| matches!(&**name, "list" | "dict"));
        is_plain && self.lends(item)
    }

    pub(super) fn pulled(
        &mut self,
        targets: &[ast::ExprId],
        made_of: ExprId,
        all: &[Type],
    ) -> Checked<(Vec<StmtKind>, Vec<ExprId>)> {
        let mut out = Vec::new();
        let mut parts = Vec::new();
        let made = match &self.tree[made_of].kind {
            ExprKind::Make(made) if matches!(self.tree[made_of].of, Type::Tuple(_)) => made.clone(),
            _ => Vec::new(),
        };
        if made.is_empty() {
            let span = self.tree[made_of].span;
            let (local, read) = self.kept(made_of);
            out.push(self.kept_in(local, made_of)?);
            parts = self.fields_of(read, all, span);
        }
        let mut last = Vec::new();
        for (one, target) in made.into_iter().zip(targets) {
            let one = match self.tree[one].kind {
                ExprKind::Into(inner) => inner,
                _ => one,
            };
            let one = self.held_as_lent(one).map_or(one, |(_, raw)| raw);
            let (local, read) = self.kept(one);
            self.kept_told(*target, one, read);
            let kept = self.kept_in(local, one)?;
            if self.hands_over(one) { &mut last } else { &mut out }.push(kept);
            parts.push(read);
        }
        out.append(&mut last);
        Ok((out, parts))
    }
}
