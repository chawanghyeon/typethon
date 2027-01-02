use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Binary, ExprKind as Ast, Many};
use types::{ExprId, ExprKind, Stmt, StmtKind, Type};

use crate::call::given::{given_by, given_by_parts};
use crate::context::FnCx;
use crate::stmt::sources::{Around, Gives, Source, wrapped};
use crate::{Checked, Failed};
use declare::name::names::{display, functions, methods};
use declare::read::given::names_in;

pub(crate) struct Step {
    pub(crate) around: Vec<Around>,
    pub(crate) made: Vec<ExprId>,
    pub(crate) is_whole: bool,
}

impl Step {
    pub(super) fn giving(self, item: ExprId) -> Self {
        Self { made: vec![item], ..self }
    }

    pub(crate) fn of(made: ExprId) -> Self {
        Self { around: Vec::new(), made: vec![made], is_whole: false }
    }

    pub(crate) fn over(source: Source, made: ExprId) -> Self {
        Self { around: source.around(Vec::new()), made: vec![made], is_whole: false }
    }

    pub(crate) fn starts(&mut self) -> Vec<StmtKind> {
        match self.around.first_mut() {
            Some(Around::Loop { before, .. }) => std::mem::take(before),
            _ => Vec::new(),
        }
    }

    pub(crate) fn beside(mut self, value: ExprId) -> Self {
        self.made.push(value);
        Self { is_whole: false, ..self }
    }

    pub(crate) fn only(&self) -> Checked<ExprId> {
        self.made.first().copied().ok_or(Failed)
    }

    pub(crate) fn loops(&self) -> usize {
        self.around.iter().filter(|one| matches!(one, Around::Loop { .. })).count()
    }
}

impl FnCx<'_, '_> {
    pub(super) fn held_by(&self, of: Option<&Type>, name: &str) -> Vec<Type> {
        let Some(decl) = self.world.library_class(name) else {
            return Vec::new();
        };
        let classes = of.iter().flat_map(|of| of.members()).filter_map(Type::class);
        let mut infos = classes.map(|id| &self.world.infos[large(id.0)]);
        let args = infos.find(|info| info.decl == decl).map(|info| info.args.clone()).unwrap_or_default();
        if args.iter().any(Type::is_unknown) { Vec::new() } else { args }
    }

    fn merged(&mut self, whole: ast::ExprId, span: Span) -> Checked<Step> {
        let mut made = self.expr(whole)?;
        if self.world.is_any(&self.of(made)) {
            made = self.library(functions::ANY_TABLE, vec![made], span)?;
        }
        if self.method_of(made, methods::AS_TABLE).is_some() {
            made = self.part_of(made, methods::AS_TABLE, Vec::new(), span)?;
        }
        if self.method_of(made, methods::VALUE_AT).is_none() {
            let text = format!("`**` takes a dict, got {}", self.of(made));
            return self.fail(Code::InvalidArgumentType, self.exprs[whole].span, text);
        }
        self.merged_made(made, span)
    }

    pub(crate) fn merged_made(&mut self, made: ExprId, span: Span) -> Checked<Step> {
        let given = self.given_out(made, span)?;
        let mut source =
            if given == made { self.entries(made, "items", span)? } else { self.drained(given, span)? };
        let pair = match source.taken() {
            Gives::Many(pair) => pair.into_iter().map(|one| self.joined_up(one, span)).collect(),
            Gives::One(item) => self.pair(&[item], span)?,
        };
        Ok(Step { around: source.around(Vec::new()), made: pair, is_whole: false })
    }

    pub(crate) fn listed(
        &mut self,
        how: Many,
        rows: &[Vec<ast::ExprId>],
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let made = self.held_rows(how, rows, wanted, span)?;
        let is_plain = |row: &Vec<ast::ExprId>| row.iter().all(|id| self.is_constant(*id));
        let is_looped = self.looped == Some(span);
        if how != Many::Set || !(is_looped || rows.len() > 2) || !rows.iter().all(is_plain) {
            return Ok(made);
        }
        let again =
            self.method_of(made, if is_looped { methods::FOLDED } else { "displayed" }).ok_or(Failed)?;
        self.send(again, made, Vec::new(), span)
    }

    fn known_rows(
        &mut self,
        how: Many,
        rows: &[Vec<ast::ExprId>],
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Vec<Type>> {
        let mut held = self.held_by(wanted, display(how).0);
        if held.is_empty() {
            held = self.held_by(self.hints.get(&span.start), display(how).0);
        }
        if held.is_empty() && rows.len() > 1 {
            held = self.held_functions(rows)?.unwrap_or_default();
        }
        Ok(held)
    }

    fn held_rows(
        &mut self,
        how: Many,
        rows: &[Vec<ast::ExprId>],
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let held = self.known_rows(how, rows, wanted, span)?;
        if how == Many::Dict && rows.iter().any(|row| row.len() == 1) {
            self.learn_spread(rows, &held)?;
        }
        let mut steps = Vec::new();
        for row in rows {
            if let (Many::Dict, [whole]) = (how, row.as_slice()) {
                steps.push(self.merged(*whole, span)?);
                continue;
            }
            let is_alone = !held.is_empty() || rows.len() < 2;
            steps.push(self.row(row, &held, is_alone)?);
        }
        if held.is_empty() && rows.len() > 1 {
            self.told_items(rows, &mut steps)?;
        }
        self.filled(how, steps, held, span)
    }

    fn row(&mut self, row: &[ast::ExprId], held: &[Type], is_alone: bool) -> Checked<Step> {
        let mut made = Vec::new();
        for (id, at) in row.iter().zip(0..) {
            made.push(match self.exprs[*id].kind {
                Ast::Star(of) => self.steps_over(of, self.exprs[*id].span),
                _ if !is_alone && self.is_empty_display(*id) => {
                    self.literal(&ast::Literal::None, self.exprs[*id].span).map(Step::of)
                }
                _ => self.item_made(*id, held.get(at)).map(Step::of),
            });
        }
        let mut whole = Step { around: Vec::new(), made: Vec::new(), is_whole: row.len() == 1 };
        for one in made {
            let one = one?;
            whole.is_whole &= one.is_whole;
            whole.around.extend(one.around);
            whole.made.extend(one.made);
        }
        Ok(whole)
    }

    pub(crate) fn is_constant(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::Unary(_, of) => self.is_constant(*of),
            Ast::Binary(_, left, right) => self.is_constant(*left) && self.is_constant(*right),
            Ast::Tuple(all) => all.iter().all(|one| self.is_constant(*one)),
            other => matches!(other, Ast::Literal(_)),
        }
    }

    pub(crate) fn is_empty_display(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::List(all) => all.is_empty(),
            Ast::Dict(all) => all.is_empty(),
            Ast::Call(call) => {
                let made = self.exprs[call.callee].name().map(|name| &**name);
                call.args.is_empty() && matches!(made, Some("list" | "dict" | "set"))
            }
            _ => false,
        }
    }

    fn told_items(&mut self, rows: &[Vec<ast::ExprId>], steps: &mut [Step]) -> Checked<()> {
        let each = |row: usize| (0..steps[row].made.len()).map(move |at| (row, at));
        let spots: Vec<(usize, usize)> = (0..steps.len()).flat_map(each).collect();
        for (row, at) in spots {
            if rows[row].len() != steps[row].made.len() || !self.is_empty_display(rows[row][at]) {
                continue;
            }
            let column = steps.iter().filter_map(|step| step.made.get(at));
            let known = column.map(|made| self.of(*made)).find(|of| of.class().is_some());
            steps[row].made[at] = self.expected(rows[row][at], known.as_ref())?;
        }
        Ok(())
    }

    pub(crate) fn steps_over(&mut self, items: ast::ExprId, span: Span) -> Checked<Step> {
        if let Ast::Many { how: Many::Each, made, over, .. } = &self.exprs[items].kind {
            return self.inside(over, &[*made], &[]);
        }
        let source = self.source(items)?;
        let step = self.step_of(source, span);
        Ok(Step { is_whole: true, ..step })
    }

    pub(super) fn places_kept(&mut self, over: &[ast::Over], span: Span) -> Checked<ExprId> {
        let mut step = self.inside(over, &[], &[])?;
        let first = self.literal_int(-1, span);
        let (spot, read) = self.kept(first);
        let one = self.literal_int(1, span);
        let next = self.add(ExprKind::Binary(Binary::Add, read, one), Type::Int, span);
        if let Some(Around::Loop { before, binds, .. }) = step.around.first_mut() {
            before.push(StmtKind::Set(spot, first));
            binds.insert(0, StmtKind::Set(spot, next));
        }
        step.made = vec![read];
        self.gathered(Many::List, step, None, span)
    }

    fn item_made(&mut self, id: ast::ExprId, held: Option<&Type>) -> Checked<ExprId> {
        let made = self.expected(id, held)?;
        self.has_value(id, made)
    }

    pub(crate) fn inside(
        &mut self,
        over: &[ast::Over],
        made: &[ast::ExprId],
        held: &[Type],
    ) -> Checked<Step> {
        let tests = over.iter().flat_map(|one| one.tests.iter().copied().chain([one.items]));
        let changed = given_by(self.exprs, &tests.chain(made.iter().copied()).collect::<Vec<_>>());
        self.forget(&changed);
        let (names, narrowed) = (self.names.clone(), self.narrowed.clone());
        let step = self.inside_scope(over, made, held);
        self.names = names;
        self.back_to(narrowed);
        step
    }

    fn inside_scope(&mut self, over: &[ast::Over], made: &[ast::ExprId], held: &[Type]) -> Checked<Step> {
        let mut around = Vec::new();
        for one in over {
            let (source, binds) = self.entered(one)?;
            around.extend(source.around(binds));
            for test in &one.tests {
                let (test, (yes, _)) = self.tested(*test)?;
                self.narrow(&yes);
                around.push(Around::If(test));
            }
        }
        let mut values = Vec::new();
        if let (Some((runner, wraps)), [id]) = (self.starting.take(), made) {
            let made = self.iterating(*id)?;
            self.told_task(runner, &self.of(made), made)?;
            let made = wraps.map_or(Ok(made), |wraps| self.wrapped_wait(wraps, made))?;
            return Ok(Step { around, made: vec![made], is_whole: false });
        }
        for (at, id) in made.iter().enumerate() {
            values.push(self.item_made(*id, held.get(at))?);
        }
        Ok(Step { around, made: values, is_whole: false })
    }

    pub(crate) fn entered(&mut self, one: &ast::Over) -> Checked<(Source, Vec<StmtKind>)> {
        let mut source =
            if one.is_async { self.waited_source(one.items)? } else { self.source_beside(one.items)? };
        let mut hidden = std::collections::BTreeSet::new();
        names_in(self.exprs, one.target, &mut hidden);
        hidden.iter().for_each(|name| {
            self.names.remove(name);
        });
        let gives = source.taken();
        let binds = self.take(one.target, gives, one.items)?;
        let bound: Vec<_> = hidden.iter().filter_map(|name| self.names.get(name).copied()).collect();
        source.after.splice(0..0, bound.into_iter().filter_map(|local| self.ends_first(local)));
        Ok((source, binds))
    }

    pub(super) fn comprehended(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        let Ast::Many { how, made, value, over } = &exprs[id].kind else {
            return Err(Failed);
        };
        let held = self.held_by(wanted, display(*how).0);
        let made: Vec<ast::ExprId> = std::iter::once(*made).chain(*value).collect();
        let step = self.inside(over, &made, &held)?;
        self.filled(*how, vec![step], held, span)
    }

    pub(crate) fn gathered(
        &mut self,
        how: Many,
        mut step: Step,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        if how == Many::Dict {
            step.made = self.pair(&step.made, span)?;
        }
        let held = self.held_by(wanted, display(how).0);
        self.filled(how, vec![step], held, span)
    }

    fn pair(&mut self, made: &[ExprId], span: Span) -> Checked<Vec<ExprId>> {
        let [whole] = made else {
            return Err(Failed);
        };
        if let ExprKind::Make(parts) = &self.tree[*whole].kind {
            return Ok(parts.clone());
        }
        match self.of(*whole) {
            Type::Tuple(all) if all.len() == 2 => {
                let parts = all.iter().enumerate();
                Ok(parts
                    .map(|(at, kind)| self.add(ExprKind::Field(*whole, at), kind.clone(), span))
                    .collect())
            }
            other => {
                let text = format!("`dict` takes pairs, got {other}");
                let fix = Fix::help("name the two parts: `{k: v for k, v in rows}`");
                self.fail_with(Code::InvalidArgumentType, span, text, fix)
            }
        }
    }

    pub(crate) fn tuple_listed(&mut self, made: ExprId, all: &[Type], span: Span) -> Checked<ExprId> {
        let takes =
            self.scope.in_program() && self.is_new(made) && !self.world.classes.borrows(&self.of(made));
        let (local, read) = if takes { self.kept(made) } else { self.lent(made) };
        let mut steps = Vec::new();
        for (at, kind) in all.iter().enumerate() {
            let part = self.add(ExprKind::Field(read, at), kind.clone(), span);
            steps.push(Step { around: Vec::new(), made: vec![part], is_whole: false });
        }
        let list = self.filled(Many::List, steps, Vec::new(), span)?;
        let of = self.of(list);
        Ok(self.add(ExprKind::Set(local, made, list), of, span))
    }

    fn whole_into(&mut self, step: &Step, out: ExprId, (how, of): (Many, &Type)) -> Option<Checked<ExprId>> {
        let item = *step.made.first()?;
        let ExprKind::Call(_, args) = &self.tree[item].kind else {
            return None;
        };
        let (read, span) = (*args.first()?, self.tree[out].span);
        if how != Many::Set || !step.is_whole || !self.world.classes.is_shared(&self.of(item)) {
            return None;
        }
        let fill = self.method_of(read, methods::FILL_SET)?;
        self.result_of(fill, span).ok()?;
        let takes = &self.world.func(fill).params.as_ref()?.get(1)?.kind;
        (takes == of).then(|| self.send(fill, read, vec![out], span))
    }

    fn joined_item(&mut self, known: &Type, of: &Type) -> Option<Type> {
        match self.wider_items(known, of) {
            Some(wider) => Some(wider),
            None if self.mixes.is_some() => Some(Type::union([known.clone(), of.clone()])),
            None => self.in_common(known, of),
        }
    }

    fn item_types(&mut self, how: Many, steps: &[Step], held: Vec<Type>, span: Span) -> Checked<Vec<Type>> {
        let count = if how == Many::Dict { 2 } else { 1 };
        let mut args = held;
        if args.is_empty() {
            for at in 0..count {
                let column: Vec<ExprId> =
                    steps.iter().filter_map(|step| step.made.get(at)).copied().collect();
                self.agree(&column)?;
            }
            args = vec![Type::Never; count];
            for step in steps {
                for (at, made) in step.made.iter().enumerate().take(count) {
                    let of = self.of(*made);
                    args[at] = match self.joined_item(&args[at], &of) {
                        Some(joined) => joined,
                        None => {
                            let column = steps.iter().filter_map(|step| step.made.get(at));
                            let all: Vec<Type> = column.map(|one| self.of(*one)).collect();
                            let key = args.first().filter(|_| at == 1).cloned();
                            let known = args[at].clone();
                            return self.no_one_item((&known, &of), (how, key.as_ref(), &all), span);
                        }
                    };
                }
            }
            args.iter_mut().filter(|arg| **arg == Type::Never).for_each(|arg| *arg = Type::Unknown);
        }
        for (at, arg) in args.iter_mut().enumerate() {
            let column: Vec<ExprId> = steps.iter().filter_map(|step| step.made.get(at)).copied().collect();
            let is_read = self.reading.displays.contains(&span.start) && self.holds_places(&column);
            self.reading.is_used |= is_read;
            *arg = if is_read { self.world.lented(arg) } else { self.lent_arg(arg, &column) };
        }
        Ok(args)
    }

    pub(crate) fn filled(
        &mut self,
        how: Many,
        mut steps: Vec<Step>,
        held: Vec<Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let (name, adds) = display(how);
        if let Some(area) = self.mixes.filter(|_| held.is_empty()) {
            steps
                .iter_mut()
                .flat_map(|step| &mut step.made)
                .for_each(|made| *made = self.only_lent(*made, area));
        }
        let is_told = !held.is_empty();
        let args = self.item_types(how, &steps, held, span)?;
        let decl = self.world.library_class(name).ok_or(Failed)?;
        let of = self.world.class_type(decl, args.clone());
        let class = of.class().ok_or(Failed)?;
        let made = self.made_of(class, Vec::new(), span)?;
        let local = self.hidden(of.clone(), span);
        let out = self.add(ExprKind::Local(local), of.clone(), span);
        let mut ready = Vec::new();
        for step in steps {
            let whole = self.whole_into(&step, out, (how, &of)).transpose()?;
            let given = match whole {
                Some(whole) => vec![whole],
                None => self.fitted_items((name, &step.made), &args, is_told)?,
            };
            ready.push((step, given, whole.is_some()));
        }
        let mut body = vec![StmtKind::Set(local, made)];
        body.extend(self.made_before_moves(&mut ready));
        let count = self.reserved(how, &ready);
        body.extend(count.map(|count| self.reserves(out, count, span)).transpose()?);
        for (at, (mut step, given, is_whole)) in ready.into_iter().enumerate() {
            if is_whole {
                body.extend(step.starts());
                body.extend(given.into_iter().map(StmtKind::Expr));
                continue;
            }
            let added = match count {
                Some(_) => self.put_at(out, (at, given), span)?,
                None => {
                    let add = self.world.method(class, adds).ok_or(Failed)?;
                    StmtKind::Expr(self.send(add, out, given, span)?)
                }
            };
            body.extend(wrapped(step.around, vec![added], span));
        }
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        Ok(self.add(ExprKind::Block(body, out), of, span))
    }

    fn made_before_moves(&mut self, ready: &mut [(Step, Vec<ExprId>, bool)]) -> Vec<StmtKind> {
        let hands_over = |given: &Vec<ExprId>| given.iter().any(|one| self.hands_over(*one));
        let Some(first) = ready.iter().position(|(_, given, _)| hands_over(given)) else {
            return Vec::new();
        };
        let mut found = Vec::new();
        let plain =
            ready[first..].iter_mut().take_while(|(step, _, is_whole)| !is_whole && step.around.is_empty());
        for given in plain.flat_map(|(_, given, _)| given) {
            if !self.is_plain_read(*given) {
                *given = self.made_first(*given, &mut found);
            }
        }
        found
    }

    fn is_plain_read(&self, made: ExprId) -> bool {
        match self.tree[made].kind {
            ExprKind::Into(of) | ExprKind::Member(of) => self.is_plain_read(of),
            ExprKind::Literal(_) | ExprKind::Local(_) => true,
            _ => false,
        }
    }

    pub(crate) fn hands_over(&self, made: ExprId) -> bool {
        match self.tree[made].kind {
            ExprKind::Into(of) | ExprKind::Member(of) => self.hands_over(of),
            ExprKind::Local(local) => {
                let name = &self.locals[large(local.0)].name;
                !self.world.classes.is_shared(&self.of(made)) && !given_by_parts(self.exprs, self.body, name)
            }
            _ => false,
        }
    }
}
