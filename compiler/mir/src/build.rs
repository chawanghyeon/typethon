use std::collections::BTreeMap;

use types::syntax::diagnostics::{Span, large, small};
use types::syntax::{Literal, Name};
use types::{ClassId, Classes, ExprId, FuncId, Function, Hold, Local, LocalId, Program, Stmt, Tree, Type};

use crate::body::kind_of;
use crate::owners::Owners;
use crate::webs::{Mark, Role};
use crate::{Block, BlockId, Body, Callee, End, Operand, Place, Step, StepKind, Value};

pub(crate) const NOWHERE: Span = Span { file: u32::MAX, start: 0, end: 0 };

pub(crate) enum Around<'a> {
    Loop { again: BlockId, out: BlockId },
    Iterator(LocalId),
    Finally { last: &'a [Stmt], unwind: BlockId },
}

pub(crate) struct Builder<'a> {
    pub(crate) program: &'a Program,
    pub(crate) tree: &'a Tree,
    pub(crate) takes: usize,
    pub(crate) captured: usize,
    pub(crate) lends: bool,
    pub(crate) makes: Option<LocalId>,
    pub(crate) stops: Vec<(ClassId, FuncId)>,
    pub(crate) is_start: bool,
    pub(crate) locals: Vec<Local>,
    pub(crate) around: Vec<Around<'a>>,
    pub(crate) temps: Vec<LocalId>,
    pub(crate) used: Vec<LocalId>,
    pub(crate) ended_here: Vec<LocalId>,
    pub(crate) lasting: Vec<LocalId>,
    pub(crate) read_by: BTreeMap<LocalId, Vec<LocalId>>,
    pub(crate) referred: Vec<(LocalId, ExprId)>,
    pub(crate) marks: Vec<Mark>,
    pub(crate) parted: Parted,
    pub(crate) depth: usize,
    pub(crate) enters: bool,
    pub(crate) answer: Option<LocalId>,
    pub(crate) exit: BlockId,
    pub(crate) unwind: BlockId,
    pub(crate) blocks: Vec<Block>,
    pub(crate) reads: Vec<(Place, Span)>,
    pub(crate) here: BlockId,
}

pub fn build(program: &Program, function: &Function) -> Body {
    let (mut locals, mut parted) = (function.locals.clone(), BTreeMap::new());
    loop {
        let (body, owners) = built(program, function, (locals.clone(), parted.clone()));
        if owners.is_empty() {
            return body;
        }
        owners.apply(&mut locals, &mut parted);
    }
}

type Parted = BTreeMap<Role, LocalId>;

fn built(program: &Program, function: &Function, (locals, parted): (Vec<Local>, Parted)) -> (Body, Owners) {
    let mut builder = Builder {
        program,
        takes: function.params.len(),
        captured: program.signatures[large(function.id.0)].captured,
        tree: &function.tree,
        lends: function.lends,
        makes: function.makes,
        stops: function.stops.clone(),
        is_start: program.starts == Some(function.id),
        locals,
        around: Vec::new(),
        temps: Vec::new(),
        used: Vec::new(),
        ended_here: Vec::new(),
        lasting: Vec::new(),
        read_by: BTreeMap::new(),
        enters: false,
        referred: Vec::new(),
        marks: Vec::new(),
        parted,
        depth: 0,
        answer: None,
        exit: BlockId(1),
        unwind: BlockId(2),
        blocks: Vec::new(),
        reads: Vec::new(),
        here: BlockId(0),
    };
    let first = builder.block();
    (builder.exit, builder.unwind) = (builder.block(), builder.block());
    if !matches!(function.result, Type::None | Type::Never) {
        let hold = if function.lends { Hold::Ref } else { Hold::Own };
        builder.answer = Some(builder.made(function.result.clone(), hold, NOWHERE));
    }
    builder.enter(first);
    builder.stmts(&function.body);
    if matches!(function.result, Type::None) {
        builder.end(End::Goto(builder.exit), NOWHERE);
    }
    builder.ended(builder.exit, End::Return);
    builder.ended(builder.unwind, End::Resume);
    let owners = builder.owners(function.params.len());
    let Builder { locals, blocks, answer, reads, .. } = builder;
    let body = Body {
        id: function.id,
        locals,
        params: function.params.clone(),
        result: function.result.clone(),
        gives: function.gives.clone(),
        lends: function.lends,
        answer,
        blocks,
        reads,
    };
    (body, owners)
}

impl<'a> Builder<'a> {
    fn ended(&mut self, block: BlockId, end: End) {
        self.enter(block);
        let returns = matches!(end, End::Return);
        let (first, rest): (Vec<usize>, Vec<usize>) =
            (0..self.locals.len()).rev().partition(|at| self.classes().holds_on(&self.locals[*at].kind));
        let (mut named, hidden): (Vec<usize>, Vec<usize>) =
            rest.into_iter().partition(|at| !self.locals[*at].name.is_empty());
        if returns {
            named.reverse();
        }
        for at in first.into_iter().chain(hidden).chain(named) {
            let local = LocalId(small(at));
            if !(returns && self.answer == Some(local)) {
                self.drop_local(local, NOWHERE);
            }
        }
        if !returns {
            std::mem::take(&mut self.stops).into_iter().for_each(|stop| self.raised_stop(stop));
        }
        self.end(end, NOWHERE);
    }

    fn raised_stop(&mut self, (stop, fails): (ClassId, FuncId)) {
        let test = self.hidden(Type::Bool, NOWHERE);
        self.set(test, Value::Raised(vec![stop]), NOWHERE);
        let (stopped, last) = (self.block(), self.block());
        self.end_into(End::Branch(Operand::Peek(Place::local(test)), stopped, last), NOWHERE, stopped);
        let error = self.hidden(self.program.error.clone(), NOWHERE);
        self.set(error, Value::Take, NOWHERE);
        self.unwind = last;
        self.fail_with(fails, vec![Operand::Move(Place::local(error))], NOWHERE);
        self.enter(last);
    }

    pub(crate) fn classes(&self) -> &'a Classes {
        &self.program.classes
    }

    pub(crate) fn drop_local(&mut self, local: LocalId, span: Span) {
        let of = &self.locals[large(local.0)];
        if of.hold == Hold::Own && self.classes().needs_drop(&of.kind) {
            self.step(StepKind::Drop(Place::local(local)), span);
        }
    }

    pub(crate) fn block(&mut self) -> BlockId {
        self.blocks.push(Block { steps: Vec::new(), end: End::Never, span: NOWHERE });
        BlockId(small(self.blocks.len() - 1))
    }

    pub(crate) fn enter(&mut self, block: BlockId) {
        self.here = block;
    }

    pub(crate) fn step(&mut self, kind: StepKind, span: Span) {
        self.blocks[large(self.here.0)].steps.push(Step { kind, span });
    }

    pub(crate) fn end(&mut self, end: End, span: Span) {
        let block = &mut self.blocks[large(self.here.0)];
        block.end = end;
        block.span = span;
    }

    pub(crate) fn end_into(&mut self, end: End, span: Span, next: BlockId) {
        self.end(end, span);
        self.enter(next);
    }

    pub(crate) fn made(&mut self, kind: Type, hold: Hold, span: Span) -> LocalId {
        self.locals.push(Local { name: Name::from(""), kind, span, hold });
        LocalId(small(self.locals.len() - 1))
    }

    pub(crate) fn hidden(&mut self, kind: Type, span: Span) -> LocalId {
        self.made(kind, Hold::Own, span)
    }

    pub(crate) fn temp(&mut self, kind: Type, span: Span) -> LocalId {
        let local = self.hidden(kind, span);
        self.drop_local(local, span);
        self.temps.push(local);
        self.ended_here.push(local);
        local
    }

    pub(crate) fn kind(&self, place: &Place) -> Type {
        kind_of(place, &self.locals, self.classes(), &self.program.values)
    }

    pub(crate) fn fail(&mut self, func: FuncId, span: Span) {
        self.fail_with(func, Vec::new(), span);
    }

    fn fail_with(&mut self, func: FuncId, args: Vec<Operand>, span: Span) {
        let (after, unwind) = (self.block(), self.unwind);
        let call = End::Call { callee: Callee::Direct(func), args, into: None, next: after, unwind };
        self.end_into(call, span, after);
        self.end(End::Never, span);
    }

    pub(crate) fn leave(&mut self, end: End, span: Span) {
        let after = self.block();
        self.end_into(end, span, after);
    }

    pub(crate) fn within<R>(&mut self, span: Span, inner: impl FnOnce(&mut Self) -> R) -> R {
        let outer = std::mem::take(&mut self.temps);
        let used = std::mem::take(&mut self.used);
        let result = inner(self);
        self.used = used;
        self.drop_temps(span);
        self.temps = outer;
        result
    }

    pub(crate) fn drop_temps(&mut self, span: Span) {
        for local in std::mem::take(&mut self.temps).into_iter().rev() {
            self.drop_local(local, span);
        }
    }

    pub(crate) fn set(&mut self, local: LocalId, value: Value, span: Span) {
        self.step(StepKind::Set(Place::local(local), value), span);
    }

    pub(crate) fn number(n: i64) -> Operand {
        Operand::Constant(Literal::Int(n))
    }

    pub(crate) fn test_of(&mut self, test: ExprId) -> Operand {
        let span = self.tree[test].span;
        let into = self.hidden(Type::Bool, span);
        self.within(span, |builder| builder.value_into(&Place::local(into), test));
        Operand::Peek(Place::local(into))
    }
}
