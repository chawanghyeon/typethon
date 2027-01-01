use types::Type;
use types::syntax::diagnostics::{Code, Edit, Fix, Sources, Span, large, small};
use types::syntax::{ExprId, ExprKind, Exprs, Stmt, StmtKind, Unary};

use crate::Checked;
use crate::ahead::{Step, path_to, within};
use crate::context::FnCx;
use crate::flow::{inner, parts, walk};
use crate::goes::{falls_off, has_yield};
use crate::unset::is_named;

const ASKS: [&str; 3] = ["isinstance", "type", "hasattr"];

fn is_quiet(exprs: &Exprs, id: ExprId) -> bool {
    let mut is_quiet = true;
    walk(exprs, id, &mut |one| {
        is_quiet &= match &exprs[one].kind {
            ExprKind::Call(call) => ASKS.iter().any(|name| is_named(exprs, call.callee, name)),
            ExprKind::Await(_) | ExprKind::Yield(_) | ExprKind::YieldFrom(_) | ExprKind::Named(..) => false,
            _ => true,
        };
    });
    is_quiet
}

fn gives_bool(exprs: &Exprs, id: ExprId) -> bool {
    match &exprs[id].kind {
        ExprKind::And(all) | ExprKind::Or(all) => all.iter().all(|one| gives_bool(exprs, *one)),
        ExprKind::Compare(..) | ExprKind::Unary(Unary::Not, _) => true,
        ExprKind::Call(_) => is_quiet(exprs, id),
        _ => false,
    }
}

fn parents(exprs: &Exprs, root: ExprId, id: ExprId) -> Option<Vec<ExprId>> {
    if root == id {
        return Some(Vec::new());
    }
    let inside = match &exprs[root].kind {
        ExprKind::Lambda(made) => made.body.iter().flat_map(parts).collect(),
        _ => inner(exprs, root),
    };
    inside.into_iter().find_map(|one| {
        let mut above = parents(exprs, one, id)?;
        above.push(root);
        Some(above)
    })
}

struct Answers<'a> {
    exprs: &'a Exprs,
    sources: &'a Sources,
    step: Step<'a>,
    above: Vec<ExprId>,
}

impl<'a> Answers<'a> {
    fn of(exprs: &'a Exprs, sources: &'a Sources, body: &'a [Stmt], id: ExprId) -> Option<Self> {
        let whole = path_to(body, exprs[id].span.start);
        let step = *within(&whole).last()?;
        let above = parts(step.stmt()).into_iter().find_map(|root| parents(exprs, root, id))?;
        Some(Self { exprs, sources, step, above })
    }

    fn text(&self, id: ExprId) -> &'a str {
        self.sources.text(self.exprs[id].span)
    }

    fn enclosed(&self, id: ExprId) -> String {
        let is_loose = matches!(
            self.exprs[id].kind,
            ExprKind::And(_)
                | ExprKind::Or(_)
                | ExprKind::Choice { .. }
                | ExprKind::Lambda(_)
                | ExprKind::Named(..)
        );
        if is_loose { format!("({})", self.text(id)) } else { self.text(id).to_owned() }
    }

    fn replaced(&self, id: ExprId, text: String) -> Edit {
        Edit { span: self.exprs[id].span, text }
    }

    fn edit(&self, at: usize, id: ExprId, answer: bool) -> Edit {
        let found = match self.above.get(at) {
            Some(held) => self.within(at, *held, id, answer),
            None => self.branch(id, answer),
        };
        let word = if answer { "True" } else { "False" };
        found.unwrap_or_else(|| self.replaced(id, word.to_owned()))
    }

    fn within(&self, at: usize, held: ExprId, id: ExprId, answer: bool) -> Option<Edit> {
        match &self.exprs[held].kind {
            ExprKind::Unary(Unary::Not, _) => Some(self.edit(at + 1, held, !answer)),
            ExprKind::And(all) => self.operand((at, held), (all, id), (true, answer)),
            ExprKind::Or(all) => self.operand((at, held), (all, id), (false, answer)),
            ExprKind::Choice { test, then, other } if *test == id => {
                Some(self.replaced(held, self.enclosed(if answer { *then } else { *other })))
            }
            ExprKind::Many { over, .. } if answer => over.iter().find_map(|one| {
                let place = one.tests.iter().position(|test| *test == id)?;
                let before = place.checked_sub(1).map_or(one.items, |before| one.tests[before]);
                let span = self.exprs[before].span.at_end().to(self.exprs[id].span);
                let text = self.sources.text(span);
                let lead = text.len() - self.text(id).len();
                (text[..lead].trim() == "if").then(|| Edit { span, text: String::new() })
            }),
            _ => None,
        }
    }

    fn operand(
        &self,
        (at, held): (usize, ExprId),
        (all, id): (&[ExprId], ExprId),
        (is_and, answer): (bool, bool),
    ) -> Option<Edit> {
        let before = &all[..all.iter().position(|one| *one == id)?];
        let is_exact = before.iter().all(|one| gives_bool(self.exprs, *one)) || self.only_tested(at, held);
        if answer != is_and {
            let is_whole = is_exact && before.iter().all(|one| is_quiet(self.exprs, *one));
            return is_whole.then(|| self.edit(at + 1, held, answer));
        }
        if !is_exact && all.last() == Some(&id) {
            return None;
        }
        let kept: Vec<ExprId> = all.iter().copied().filter(|one| *one != id).collect();
        let word = if is_and { " and " } else { " or " };
        let is_bare = |one: ExprId| matches!(self.exprs[one].kind, ExprKind::And(_) | ExprKind::Or(_));
        let text = match kept[..] {
            [only] if is_bare(only) => self.text(only).to_owned(),
            _ => kept.iter().map(|one| self.enclosed(*one)).collect::<Vec<_>>().join(word),
        };
        Some(self.replaced(held, text))
    }

    fn only_tested(&self, at: usize, id: ExprId) -> bool {
        let Some(held) = self.above.get(at + 1) else {
            return matches!(
                self.step.stmt().kind,
                StmtKind::If { .. } | StmtKind::While(..) | StmtKind::Assert(..)
            );
        };
        match &self.exprs[*held].kind {
            ExprKind::And(_) | ExprKind::Or(_) => self.only_tested(at + 1, *held),
            ExprKind::Many { over, .. } => over.iter().any(|one| one.tests.contains(&id)),
            ExprKind::Choice { test, .. } => *test == id,
            ExprKind::Unary(Unary::Not, _) => true,
            _ => false,
        }
    }

    fn branch(&self, id: ExprId, answer: bool) -> Option<Edit> {
        let stmt = self.step.stmt();
        match &stmt.kind {
            StmtKind::Assert(test, _) if answer && *test == id => Some(self.removed(stmt)),
            StmtKind::If { test, then, other } if *test == id => self.settled(stmt, (then, other), answer),
            _ => None,
        }
    }

    fn removed(&self, stmt: &Stmt) -> Edit {
        let after = self.sources.text(stmt.span.at_end().to(self.sources.line_end(stmt.span)));
        let shares = self.sources.indent(stmt.span).is_none()
            || !matches!(after.trim().chars().next(), None | Some('#'));
        if shares || self.step.block.len() == 1 {
            return Edit { span: stmt.span, text: "pass".to_owned() };
        }
        Edit { span: self.sources.whole_lines(stmt.span), text: String::new() }
    }

    fn settled(&self, stmt: &Stmt, (then, other): (&[Stmt], &[Stmt]), answer: bool) -> Option<Edit> {
        let follows = self.sources.text(stmt.span).starts_with("elif");
        let runs = if answer { then } else { other };
        let indent = self.sources.indent(stmt.span)?;
        let whole = self.sources.whole_lines(stmt.span);
        let is_alone = self.step.block.len() == 1;
        let text = match (answer, runs.first()) {
            (true, _) if follows => format!("{indent}else:\n{}", self.written(then)?),
            (true, _) => self.moved_out(then, indent)?,
            (false, None) if is_alone && !follows => format!("{indent}pass\n"),
            (false, None) => String::new(),
            (false, Some(first)) => self.other_kept(first, (other, follows), indent)?,
        };
        Some(Edit { span: whole.to(self.after_end(runs, whole)), text })
    }

    fn other_kept(&self, first: &Stmt, (other, follows): (&[Stmt], bool), indent: &str) -> Option<String> {
        let is_chained = self.sources.text(first.span).starts_with("elif");
        let rest = self.sources.text(self.sources.whole_lines(first.span));
        Some(match (follows, is_chained) {
            (false, false) => self.moved_out(other, indent)?,
            (true, true) => rest.to_owned(),
            (false, true) => format!("{indent}{}", rest.trim_start().strip_prefix("el")?),
            (true, false) => format!("{indent}else:\n{}", self.written(other)?),
        })
    }

    fn after_end(&self, runs: &[Stmt], whole: Span) -> Span {
        let rest = &self.step.block[self.step.at + 1..];
        let binds = rest.iter().any(|stmt| !crate::given::stored_here(self.exprs, stmt).is_empty());
        let is_kept = runs.is_empty() || binds || has_yield(self.exprs, rest) || falls_off(self.exprs, runs);
        let last = rest.last().filter(|_| !is_kept && self.step.parent.is_some());
        last.map_or(whole, |last| self.sources.whole_lines(last.span))
    }

    fn written(&self, body: &[Stmt]) -> Option<&'a str> {
        let (first, last) = (body.first()?, body.last()?);
        self.sources.indent(first.span)?;
        let end = self.sources.whole_lines(last.span);
        let above =
            self.sources.text(Span { start: 0, end: self.sources.whole_lines(first.span).start, ..end });
        let notes = above.lines().rev().take_while(|line| {
            let line = line.trim();
            line.is_empty() || line.starts_with('#')
        });
        let long: usize = notes.map(|line| line.len() + 1).sum();
        let start = above.len() - long;
        Some(self.sources.text(Span { start: small(start), ..end }))
    }

    fn moved_out(&self, body: &[Stmt], indent: &str) -> Option<String> {
        let Some(text) = self.written(body) else {
            let span = body.first()?.span.to(body.last()?.span);
            let is_one = !self.sources.text(span).contains('\n');
            return is_one.then(|| format!("{indent}{}\n", self.sources.text(span)));
        };
        let extra = self.sources.indent(body.first()?.span)?.len() - indent.len();
        if text.contains("\"\"\"") || text.contains("'''") {
            return None;
        }
        let shorter = text.lines().map(|line| match line.get(..extra) {
            Some(lead) if lead.trim().is_empty() => format!("{}\n", &line[extra..]),
            _ => format!("{}\n", line.trim_start()),
        });
        Some(shorter.collect())
    }
}

impl FnCx<'_, '_> {
    fn has_copies(&self, id: ExprId) -> bool {
        let func = self.world.func(self.id);
        let own = func.decl.and_then(|decl| decl.params.first()).filter(|_| func.home.is_some());
        let subject = match &self.exprs[id].kind {
            ExprKind::Call(call) => call.args.first().copied(),
            ExprKind::Compare(left, _) => Some(*left),
            _ => Some(id),
        };
        let is_own = own.zip(subject).is_some_and(|(own, id)| is_named(self.exprs, id, &own.name));
        is_own || !self.scope.vars.is_empty()
    }

    pub(crate) fn without_test(&self, id: ExprId, answer: bool, is_sure: bool) -> Fix {
        let text = self.world.input.sources.text(self.exprs[id].span);
        let word = if answer { "True" } else { "False" };
        if self.has_copies(id) {
            return Fix::help(format!(
                "leave out `{text}`, which has one answer in each copy the compiler makes of this function"
            ));
        }
        let plain = || Fix::help(format!("leave out `{text}`, which is always {word}"));
        if !is_quiet(self.exprs, id) || self.exprs[id].span.file > 0 || self.scope.unit > 0 {
            return plain();
        }
        let body = &self.world.units[0].module.body;
        let Some(answers) = Answers::of(self.exprs, self.world.input.sources, body, id) else {
            return plain();
        };
        let edit = answers.edit(0, id, answer);
        let done = if edit.text == word { format!("write `{word}` for") } else { "leave out".to_owned() };
        let told = format!("{done} `{text}`, which is always {word}");
        if is_sure { Fix::safe(told, vec![edit]) } else { Fix::unsafe_one(told, vec![edit]) }
    }

    pub(crate) fn asked_in(&self, part: ExprId) -> ExprId {
        let body = &self.world.units[self.scope.unit].module.body;
        let sources = self.world.input.sources;
        let above = Answers::of(self.exprs, sources, body, part);
        above.and_then(|answers| answers.above.first().copied()).unwrap_or(part)
    }

    fn told_answer<T>(&mut self, (part, value): (ExprId, ExprId), told: Told, text: String) -> Checked<T> {
        let asked = self.asked_in(part);
        let fix = if told.is_same {
            self.without_test(asked, told.answer, told.is_sure)
        } else {
            Fix::help("annotate the value with a union or a class that has subclasses, or remove the test")
        };
        self.fail_with(Code::InvalidArgumentType, self.exprs[value].span, text, fix)
    }

    fn is_told_apart(&self, of: &Type, wanted: &[Type]) -> bool {
        let is_program = |one: &Type| match one.class() {
            Some(class) => {
                let decl = self.world.infos[large(class.0)].decl;
                self.world.class_decls[decl].unit == 0 && self.world.members_of(class).is_none()
            }
            None => true,
        };
        let is_in = |one: &Type| wanted.iter().any(|class| self.world.fits(one, class));
        let is_same = |one: &Type| self.world.passes_for(one).is_none() && (is_in(one) || is_program(one));
        of.members().iter().all(is_same)
    }

    fn is_left(&self, made: types::ExprId) -> bool {
        let (types::ExprKind::Member(of) | types::ExprKind::Copy(of)) = self.tree[made].kind else {
            return false;
        };
        let was = self.of(of);
        was.members().iter().filter(|one| **one != Type::None).count() > 1 || self.is_left(of)
    }

    fn is_compared(&self, id: ExprId) -> bool {
        let func = self.world.func(self.id);
        let second = func.decl.and_then(|decl| decl.params.get(1));
        matches!(&*func.name, "__eq__" | "__ne__")
            && second.is_some_and(|param| is_named(self.exprs, id, &param.name))
    }

    pub(crate) fn one_answer(
        &mut self,
        at: (ExprId, ExprId),
        made: types::ExprId,
        (wanted, is_exact, negated): (&[Type], bool, bool),
    ) -> Checked<()> {
        let of = crate::lent::inside(&self.of(made)).clone();
        let all = of.members();
        let is_mixed = wanted.iter().any(|one| self.world.is_mixin(one));
        if self.exprs[at.0].span.file > 0 || is_mixed || self.is_undecided(at.1, made, all) {
            return Ok(());
        }
        let is_closed = all.len() > 1 || self.exact_class(made).is_some();
        let Some(in_all) = self.one_side(&of, wanted, (is_closed, is_exact)) else {
            return Ok(());
        };
        let told = Told {
            answer: in_all != negated,
            is_sure: !all.iter().any(|one| is_loose_number(one, wanted)),
            is_same: self.is_told_apart(&of, wanted),
        };
        let text = self.answer_text(&of, wanted, (is_closed, is_exact, in_all));
        self.told_answer(at, told, text)
    }

    fn is_undecided(&mut self, id: ExprId, made: types::ExprId, all: &[Type]) -> bool {
        if all.iter().any(|one| self.is_error(one).unwrap_or(true)) {
            return true;
        }
        let is_loose = |one: &Type| one.is_unknown() || *one == Type::Never || self.world.is_any(one);
        let is_put = || self.spot(made).is_some_and(|spot| self.put.contains(&spot));
        self.is_compared(id) || (all.len() == 1 && self.is_left(made)) || is_put() || all.iter().any(is_loose)
    }

    fn one_side(&self, of: &Type, wanted: &[Type], (is_closed, is_exact): (bool, bool)) -> Option<bool> {
        let all = of.members();
        let is_in = |one: &Type| self.is_one_of(one, wanted, is_exact);
        let is_alone = is_closed && all.len() == 1;
        let may_be = |one: &Type| !is_alone && wanted.iter().any(|class| self.world.may_be_both(class, one));
        let has_below = is_exact && !is_closed && of.class().is_some();
        if has_below || all.iter().any(|one| may_be(one) && !is_in(one)) {
            return None;
        }
        let inside = all.iter().filter(|one| is_in(one)).count();
        (inside == 0 || inside == all.len()).then_some(inside > 0)
    }

    fn is_one_of(&self, one: &Type, wanted: &[Type], is_exact: bool) -> bool {
        wanted.iter().any(|class| {
            let is_bool = *one == Type::Bool && *class == Type::Int && !is_exact;
            is_bool || (self.world.fits(one, class) && (!is_exact || self.world.fits(class, one)))
        })
    }

    fn answer_text(
        &self,
        of: &Type,
        wanted: &[Type],
        (is_closed, is_exact, in_all): (bool, bool, bool),
    ) -> String {
        let is_apart = of.members().len() > 1 && !in_all;
        if is_apart && is_exact {
            return format!("this {of} value has none of these types, so the test has one answer");
        }
        let has_below = !is_closed && of.class().is_some_and(|class| self.world.classes[class].is_open);
        match (wanted.first(), in_all) {
            (Some(class), _) if is_apart => {
                format!("this {of} value is never a `{class}`, so the test is always False")
            }
            (Some(class), true) if has_below => {
                format!("every `{of}` is a `{class}`, so the test is always True")
            }
            (Some(class), false) if has_below => {
                format!("a `{of}` is never a `{class}`, so the test is always False")
            }
            _ => format!("this value is always {of}, so the test has one answer"),
        }
    }
}

fn is_loose_number(one: &Type, wanted: &[Type]) -> bool {
    let has = |kind: &Type| wanted.contains(kind);
    (*one == Type::Float && (has(&Type::Int) || has(&Type::Float) || has(&Type::Bool)))
        || (*one == Type::Int && has(&Type::Bool))
}

struct Told {
    answer: bool,
    is_sure: bool,
    is_same: bool,
}
