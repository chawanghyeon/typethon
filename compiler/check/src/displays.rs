use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Many};
use types::{ExprId, ExprKind, Stmt, StmtKind, Type};

use crate::context::{FnCx, names_in};
use crate::infer::Binding;
use crate::sources::{Around, Gives, Source, wrapped};
use crate::{Checked, Failed};

pub(crate) struct Step {
    pub(crate) around: Vec<Around>,
    made: Vec<ExprId>,
}

impl Step {
    pub(crate) fn of(made: ExprId) -> Self {
        Self { around: Vec::new(), made: vec![made] }
    }

    pub(crate) fn over(source: Source, made: ExprId) -> Self {
        Self { around: source.around(Vec::new()), made: vec![made] }
    }

    pub(crate) fn starts(&mut self) -> Vec<StmtKind> {
        match self.around.first_mut() {
            Some(Around::Loop { before, .. }) => std::mem::take(before),
            _ => Vec::new(),
        }
    }

    pub(crate) fn only(&self) -> Checked<ExprId> {
        self.made.first().copied().ok_or(Failed)
    }

    pub(crate) fn loops(&self) -> usize {
        self.around.iter().filter(|one| matches!(one, Around::Loop { .. })).count()
    }
}

fn library(how: Many) -> (&'static str, &'static str) {
    match how {
        Many::Set => ("set", "add"),
        Many::Dict => ("dict", "__setitem__"),
        Many::List | Many::Each => ("list", "append"),
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn held_by(&self, of: Option<&Type>, name: &str) -> Vec<Type> {
        let Some(decl) = self.world.library_class(name) else {
            return Vec::new();
        };
        let classes = of.iter().flat_map(|of| of.members()).filter_map(Type::class);
        let mut infos = classes.map(|id| &self.world.infos[large(id.0)]);
        let args = infos.find(|info| info.decl == decl).map(|info| info.args.clone()).unwrap_or_default();
        if args.iter().any(Type::is_unknown) { Vec::new() } else { args }
    }

    fn merged(&mut self, whole: ast::ExprId, span: Span) -> Checked<Step> {
        let made = self.expr(whole)?;
        if self.method_of(made, "value_at").is_none() {
            let text = format!("`**` takes a dict, got {}", self.of(made));
            return self.fail(Code::InvalidArgumentType, self.exprs[whole].span, text);
        }
        let mut source = self.entries(made, "items", span)?;
        let Gives::Many(pair) = source.taken() else {
            return Err(Failed);
        };
        let pair = pair.into_iter().map(|one| self.joined_up(one, span)).collect();
        Ok(Step { around: source.around(Vec::new()), made: pair })
    }

    pub(crate) fn listed(
        &mut self,
        how: Many,
        rows: &[Vec<ast::ExprId>],
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let held = self.held_by(wanted, library(how).0);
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
        let made = self.filled(how, steps, held, span)?;
        let is_plain =
            |row: &Vec<ast::ExprId>| row.iter().all(|id| matches!(self.exprs[*id].kind, Ast::Literal(_)));
        if how != Many::Set || rows.len() < 3 || !rows.iter().all(is_plain) {
            return Ok(made);
        }
        let shown = self.method_of(made, "displayed").ok_or(Failed)?;
        self.send(shown, made, Vec::new(), span)
    }

    fn row(&mut self, row: &[ast::ExprId], held: &[Type], is_alone: bool) -> Checked<Step> {
        let mut made = Vec::new();
        for (id, at) in row.iter().zip(0..) {
            made.push(match self.exprs[*id].kind {
                Ast::Star(of) => self.steps_over(of, self.exprs[*id].span),
                _ if !is_alone && self.is_empty_display(*id) => {
                    self.literal(&ast::Literal::None, self.exprs[*id].span).map(Step::of)
                }
                _ => self.expected(*id, held.get(at)).map(Step::of),
            });
        }
        let mut whole = Step { around: Vec::new(), made: Vec::new() };
        for one in made {
            let one = one?;
            whole.around.extend(one.around);
            whole.made.extend(one.made);
        }
        Ok(whole)
    }

    fn is_empty_display(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::List(all) => all.is_empty(),
            Ast::Dict(all) => all.is_empty(),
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
        Ok(self.step_of(source, span))
    }

    pub(crate) fn started(&mut self, items: ast::ExprId, wraps: Option<usize>) -> Checked<ExprId> {
        let span = self.exprs[items].span;
        let step = match &self.exprs[items].kind {
            Ast::Many { how: Many::Each | Many::List, made, over, .. } => {
                self.wraps = wraps;
                let step = self.inside(over, &[*made], &[]);
                self.wraps = None;
                step?
            }
            _ => self.steps_over(items, span)?,
        };
        self.gathered(Many::List, step, None, span)
    }

    fn inside(&mut self, over: &[ast::Over], made: &[ast::ExprId], held: &[Type]) -> Checked<Step> {
        let (names, narrowed) = (self.names.clone(), self.narrowed.clone());
        let step = self.inside_scope(over, made, held);
        self.names = names;
        self.narrowed = narrowed;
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
        if let (Some(wraps), [id]) = (self.wraps.take(), made) {
            let made = self.iterating(*id)?;
            return Ok(Step { around, made: vec![self.wrapped_wait(wraps, made)?] });
        }
        for (at, id) in made.iter().enumerate() {
            values.push(self.expected(*id, held.get(at))?);
        }
        Ok(Step { around, made: values })
    }

    pub(crate) fn entered(&mut self, one: &ast::Over) -> Checked<(Source, Vec<StmtKind>)> {
        let mut source = if one.is_async { self.waited_source(one.items)? } else { self.source(one.items)? };
        let mut hidden = std::collections::BTreeSet::new();
        names_in(self.exprs, one.target, &mut hidden);
        hidden.iter().for_each(|name| {
            self.names.remove(name);
        });
        let gives = source.taken();
        let binds = self.take(one.target, gives, one.items)?;
        Ok((source, binds))
    }

    pub(crate) fn comprehended(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        let Ast::Many { how, made, value, over } = &exprs[id].kind else {
            return Err(Failed);
        };
        let held = self.held_by(wanted, library(*how).0);
        let made: Vec<ast::ExprId> = std::iter::once(*made).chain(*value).collect();
        let step = self.inside(over, &made, &held)?;
        self.filled(*how, vec![step], held, span)
    }

    pub(crate) fn collected(
        &mut self,
        how: Many,
        items: ast::ExprId,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let step = self.steps_over(items, span)?;
        self.gathered(how, step, wanted, span)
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
        let held = self.held_by(wanted, library(how).0);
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
            other => self.fail(Code::InvalidArgumentType, span, format!("`dict` takes pairs, got {other}")),
        }
    }

    pub(crate) fn tuple_listed(&mut self, made: ExprId, all: &[Type], span: Span) -> Checked<ExprId> {
        let (local, read) = self.lent(made);
        let mut steps = Vec::new();
        for (at, kind) in all.iter().enumerate() {
            let part = self.add(ExprKind::Field(read, at), kind.clone(), span);
            steps.push(Step { around: Vec::new(), made: vec![part] });
        }
        let list = self.filled(Many::List, steps, Vec::new(), span)?;
        let of = self.of(list);
        Ok(self.add(ExprKind::Set(local, made, list), of, span))
    }

    pub(crate) fn filled(
        &mut self,
        how: Many,
        steps: Vec<Step>,
        held: Vec<Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let (name, adds) = library(how);
        let count = if how == Many::Dict { 2 } else { 1 };
        let mut args = held;
        if args.is_empty() {
            args = vec![Type::Never; count];
            for step in &steps {
                for (arg, made) in args.iter_mut().zip(&step.made) {
                    *arg = self.one_type(arg, &self.of(*made), span)?;
                }
            }
            args.iter_mut().filter(|arg| **arg == Type::Never).for_each(|arg| *arg = Type::Unknown);
        }
        for (at, arg) in args.iter_mut().enumerate() {
            let column: Vec<ExprId> = steps.iter().filter_map(|step| step.made.get(at)).copied().collect();
            *arg = self.lent_arg(arg, &column);
        }
        let decl = self.world.library_class(name).ok_or(Failed)?;
        let of = self.world.class_type(decl, args.clone());
        let class = of.class().ok_or(Failed)?;
        let made = self.made_of(class, Vec::new(), span)?;
        let local = self.hidden(of.clone(), span);
        let out = self.add(ExprKind::Local(local), of.clone(), span);
        let mut body = vec![StmtKind::Set(local, made)];
        for step in steps {
            let add = self.world.method(class, adds).ok_or(Failed)?;
            let mut given = Vec::new();
            for (made, arg) in step.made.iter().zip(&args) {
                given.push(match self.fitted(*made, arg) {
                    Some(fitted) => fitted,
                    None => {
                        let (got, at) = (self.of(*made), self.tree[*made].span);
                        let text = format!("this item is {got}, but the {name} holds {arg}");
                        return self.fail(Code::InvalidAssignment, at, text);
                    }
                });
            }
            let added = StmtKind::Expr(self.send(add, out, given, span)?);
            body.extend(wrapped(step.around, vec![added], span));
        }
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        Ok(self.add(ExprKind::Block(body, out), of, span))
    }

    pub(crate) fn is_open_type(&self, of: &Type) -> bool {
        of.class().is_some_and(|id| self.world.infos[large(id.0)].args.iter().any(Type::is_unknown))
    }

    pub(crate) fn learn_from(&mut self, made: ExprId, wanted: &Type) -> bool {
        let of = self.of(made);
        let (ExprKind::Local(local), true) = (&self.tree[made].kind, self.is_open_type(&of)) else {
            return false;
        };
        let decl = |of: &Type| of.class().map(|id| self.world.infos[large(id.0)].decl);
        let kind = wanted.members().iter().find(|one| decl(one) == decl(&of)).cloned();
        let at = self.locals[large(local.0)].span;
        kind.filter(|kind| !self.is_open_type(kind)).is_some_and(|kind| self.learn(at, kind))
    }

    pub(crate) fn learn_by_method(&mut self, made: ExprId, name: &str, given: &[ast::ExprId]) -> bool {
        let Some(class) = self.of(made).class() else {
            return false;
        };
        let decl = self.world.infos[large(class.0)].decl;
        let home = &self.world.class_decls[decl];
        let (Some((_, method, _)), unit) = (home.method(name), home.unit) else {
            return false;
        };
        let vars = self.world.class_vars(decl);
        let mut binding = Binding { unit, found: vec![None; vars.len()], vars: &vars };
        for (param, id) in method.params.iter().skip(1).zip(given) {
            let Ok(value) = self.expr(*id) else {
                return false;
            };
            if let Some(annotation) = param.annotation {
                let got = self.of(value);
                binding.bind(self.world, annotation, &got);
            }
        }
        let found: Option<Vec<Type>> = binding.found.into_iter().collect();
        let Some(args) =
            found.filter(|args| !args.iter().any(|arg| arg.is_unknown() || self.is_open_type(arg)))
        else {
            return false;
        };
        let kind = self.world.class_type(decl, args);
        self.learn_from(made, &kind)
    }

    pub(crate) fn still_open(&mut self) {
        let open: Vec<usize> =
            (0..self.locals.len()).filter(|at| self.is_open_type(&self.locals[*at].kind)).collect();
        for at in open {
            let local = &self.locals[at];
            if local.name.is_empty() {
                continue;
            }
            let (name, span) = (local.name.clone(), local.span);
            let class = local.kind.class().map(|id| self.world.classes[id].name.clone());
            let class = class.unwrap_or_else(|| "list".into());
            let is_dict = &*class == "dict";
            let held = if is_dict { "str, int" } else { "int" };
            let first = match &*class {
                "dict" => "set a key",
                "set" => "add to it",
                _ => "append to it",
            };
            let text =
                format!("cannot infer the type of `{name}`; {first} or annotate it like `{class}[{held}]`");
            let fix = Fix::help(format!("write `{name}: {class}[...] = ...`"));
            self.world.error_with(Code::MissingAnnotation, span, text, fix);
        }
    }
}
