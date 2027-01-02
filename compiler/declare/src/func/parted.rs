use std::collections::BTreeSet;
use types::syntax::Literal;
use types::syntax::diagnostics::{APART, Code, Diagnostic, Edit, Fix, large};
use types::{ExprId, ExprKind, FuncId, Function, LocalId, Mode, Stmt, StmtKind, Type};

use crate::world::{PROGRAM, World};

#[derive(Default)]
struct Given {
    params: BTreeSet<usize>,
    values: BTreeSet<usize>,
    is_new: bool,
}

struct Trace<'a> {
    world: &'a World<'a>,
    function: &'a Function,
    sets: Vec<(LocalId, ExprId)>,
    seen: BTreeSet<LocalId>,
    given: Given,
}

fn blocks(kind: &StmtKind) -> Vec<&[Stmt]> {
    match kind {
        StmtKind::If(_, one, other)
        | StmtKind::While(_, one, other)
        | StmtKind::For(_, one, other)
        | StmtKind::Finally(one, other) => vec![one, other],
        StmtKind::Try(body, handlers, other) => {
            let caught = handlers.iter().map(|one| one.body.as_slice());
            [body.as_slice(), other.as_slice()].into_iter().chain(caught).collect()
        }
        _ => Vec::new(),
    }
}

fn each(body: &[Stmt], told: &mut impl FnMut(&StmtKind)) {
    for stmt in body {
        told(&stmt.kind);
        blocks(&stmt.kind).into_iter().for_each(|block| each(block, told));
    }
}

impl Trace<'_> {
    fn local(&mut self, local: LocalId) {
        let at = large(local.0);
        match self.function.params.get(at) {
            Some(Mode::Keep) => self.given.is_new = true,
            Some(_) => {
                self.given.params.insert(at);
            }
            None if self.seen.insert(local) => {
                let made: Vec<ExprId> =
                    self.sets.iter().filter(|(into, _)| *into == local).map(|(_, from)| *from).collect();
                self.given.is_new |= made.is_empty();
                made.into_iter().for_each(|from| self.value(from));
            }
            None => {}
        }
    }

    fn called(&mut self, func: FuncId, lends: bool, args: &[ExprId]) {
        let params = self.world.func(func).params.iter().flatten();
        let is_shared = |of: &Type| match of {
            Type::Lent(of) | Type::To(of) => self.world.classes.is_shared(of),
            of => self.world.classes.is_shared(of),
        };
        let given = params.zip(args).filter(|(param, _)| !is_shared(&param.kind));
        let lenders: Vec<ExprId> = given.filter(|_| lends).map(|(_, arg)| *arg).collect();
        self.given.is_new |= lenders.is_empty();
        lenders.into_iter().for_each(|arg| self.value(arg));
    }

    fn value(&mut self, id: ExprId) {
        let made = &self.function.tree[id];
        match &made.kind {
            ExprKind::Literal(Literal::None) => {}
            ExprKind::Local(local) => self.local(*local),
            ExprKind::Global(at) => {
                self.given.values.insert(*at);
            }
            ExprKind::Field(of, _)
            | ExprKind::Member(of)
            | ExprKind::Into(of)
            | ExprKind::Lend(of)
            | ExprKind::Take(of)
            | ExprKind::Refer(of, _)
            | ExprKind::Set(_, _, of)
            | ExprKind::Block(_, of) => self.value(*of),
            ExprKind::Choice(_, one, other) | ExprKind::And(one, other) | ExprKind::Or(one, other) => {
                self.value(*one);
                self.value(*other);
            }
            ExprKind::Call(func, args) | ExprKind::Virtual(func, args) => {
                let lends = self.world.func(*func).lends || holds_lent(&made.of);
                self.called(*func, lends, args);
            }
            _ => self.given.is_new = true,
        }
    }
}

fn holds_lent(of: &Type) -> bool {
    of.lent().is_some() || matches!(of, Type::Union(all) if all.iter().any(holds_lent))
}

impl World<'_> {
    fn may_lend(&self, function: &Function) -> bool {
        let func = self.func(function.id);
        let is_shown = !self.input.is_program
            && !func.name.starts_with(['_'])
            && !func.name.contains(APART)
            && func.scope.vars.is_empty();
        let result = &function.result;
        let is_kept = self.classes.is_shared(result) || self.classes.holds_on(result);
        let is_function = result.class().is_some_and(|class| self.classes[class].is_function);
        let is_apart = function.lends || self.as_tasks.contains(&function.id);
        func.scope.in_program() && !is_shown && !is_apart && !is_kept && !is_function
    }

    fn traced(&self, function: &Function) -> Given {
        let (mut sets, mut ends) = (Vec::new(), Vec::new());
        let mut told = |kind: &StmtKind| match kind {
            StmtKind::Set(local, from) | StmtKind::Refer(local, from) => sets.push((*local, *from)),
            StmtKind::Return(Some(value)) => ends.push(*value),
            _ => {}
        };
        each(&function.body, &mut told);
        for made in function.tree.exprs() {
            match &made.kind {
                ExprKind::Block(body, _) => each(body, &mut told),
                ExprKind::Set(local, from, _) => told(&StmtKind::Set(*local, *from)),
                _ => {}
            }
        }
        let given = Given::default();
        let mut trace = Trace { world: self, function, sets, seen: BTreeSet::new(), given };
        ends.iter().for_each(|end| trace.value(*end));
        trace.given
    }

    fn lent_part(&self, function: &Function) -> Option<Diagnostic> {
        let func = self.func(function.id);
        let annotation = func.decl.filter(|_| self.may_lend(function))?.result?;
        let given = self.traced(function);
        let from = match (given.params.first(), given.values.first()) {
            _ if given.is_new => return None,
            (Some(at), _) => {
                format!("a part of `{}`, which its caller only lends", function.locals[*at].name)
            }
            (None, at) => format!("a part of the module value `{}`", self.value_name(*at?)),
        };
        let span = self.units[PROGRAM].module.exprs[annotation].span;
        let written = self.input.sources.text(span);
        let mut edits = vec![Edit { span, text: format!("borrow[{written}]") }];
        if self.special(0, "borrow").is_none() {
            edits.extend(self.import_edit(0, "from typethon import borrow"));
        }
        let text = format!("`{}` returns {from}", func.name);
        let fix = Fix::safe("declare the result `borrow[...]`", edits);
        Some(Diagnostic::new(Code::MoveOutOfBorrow, span, text).with(fix))
    }

    pub(crate) fn told_lent_parts(&mut self) {
        let found: Vec<_> =
            self.done.iter().filter_map(|done| self.lent_part(done).map(|error| (done.id, error))).collect();
        for (id, error) in found {
            self.func_mut(id).is_broken = true;
            self.errors.push(error);
        }
    }
}
