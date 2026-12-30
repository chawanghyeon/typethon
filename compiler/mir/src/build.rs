use types::syntax::diagnostics::{Span, large, small};
use types::syntax::{Literal, Name};
use types::{ExprId, Function, Local, LocalId, Stmt, StmtKind, Tree, Type};

use crate::{Block, BlockId, Body, End, Operand, Step, StepKind, Value};

pub(crate) struct Around {
    pub(crate) again: BlockId,
    pub(crate) out: BlockId,
}

pub(crate) struct Builder<'a> {
    pub(crate) tree: &'a Tree,
    pub(crate) locals: Vec<Local>,
    pub(crate) loops: Vec<Around>,
    blocks: Vec<Block>,
    here: BlockId,
}

pub fn build(function: &Function) -> Body {
    let mut builder = Builder {
        tree: &function.tree,
        locals: function.locals.clone(),
        loops: Vec::new(),
        blocks: Vec::new(),
        here: BlockId(0),
    };
    let first = builder.block();
    builder.enter(first);
    builder.stmts(&function.body);
    if function.result == Type::None {
        builder.end(End::Return(None), Span { file: 0, start: 0, end: 0 });
    }
    let Builder { locals, blocks, .. } = builder;
    Body { id: function.id, locals, params: function.params, result: function.result.clone(), blocks }
}

impl Builder<'_> {
    pub(crate) fn block(&mut self) -> BlockId {
        let span = Span { file: 0, start: 0, end: 0 };
        self.blocks.push(Block { steps: Vec::new(), end: End::Never, span });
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

    pub(crate) fn hidden(&mut self, kind: Type, span: Span) -> LocalId {
        self.locals.push(Local { name: Name::from(""), kind, span });
        LocalId(small(self.locals.len() - 1))
    }

    pub(crate) fn raise(&mut self, name: &str, message: &str, span: Span) {
        self.end(End::Raise { name: name.into(), message: message.into() }, span);
    }

    pub(crate) fn stmts(&mut self, body: &[Stmt]) {
        for stmt in body {
            self.stmt(stmt);
        }
    }

    fn leave(&mut self, end: End, span: Span) {
        let after = self.block();
        self.end_into(end, span, after);
    }

    fn stmt(&mut self, stmt: &Stmt) {
        let span = stmt.span;
        match &stmt.kind {
            StmtKind::Expr(id) => {
                self.value(*id);
            }
            StmtKind::Set(local, id) => self.value_into(*local, *id),
            StmtKind::SetGlobal(at, id) => {
                let value = self.operand(*id);
                self.step(StepKind::SetGlobal(*at, value), span);
            }
            StmtKind::Return(value) => self.returned(*value, span),
            StmtKind::Raise(error) => {
                let end = End::Raise { name: error.name.clone(), message: error.message.clone() };
                self.leave(end, span);
            }
            StmtKind::Break | StmtKind::Continue => self.jump(matches!(stmt.kind, StmtKind::Break), span),
            StmtKind::If(test, then, other) => self.if_stmt(*test, then, other),
            StmtKind::While(test, body, other) => self.while_stmt(*test, body, other),
            StmtKind::For(range, body, other) => self.for_stmt(range, (body, other), span),
        }
    }

    fn jump(&mut self, leaves: bool, span: Span) {
        if let Some(around) = self.loops.last() {
            let to = if leaves { around.out } else { around.again };
            self.leave(End::Goto(to), span);
        }
    }

    fn returned(&mut self, value: Option<ExprId>, span: Span) {
        let value = value.and_then(|id| self.value(id));
        self.leave(End::Return(value), span);
    }

    pub(crate) fn set(&mut self, local: LocalId, value: Value, span: Span) {
        self.step(StepKind::Set(local, value), span);
    }

    pub(crate) fn number(n: i64) -> Operand {
        Operand::Constant(Literal::Int(n))
    }
}
