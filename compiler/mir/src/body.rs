use types::syntax::diagnostics::Span;
use types::syntax::{Binary, Compare, Literal, Name, Unary};
use types::{FuncId, Local, LocalId, Type};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct BlockId(pub u32);

#[derive(Debug, Clone, PartialEq)]
pub enum Operand {
    Local(LocalId),
    Constant(Literal),
}

#[derive(Debug, Clone)]
pub enum Value {
    Use(Operand),
    Global(usize),
    Unary(Unary, Operand),
    Binary(Binary, Operand, Operand),
    Compare(Compare, Operand, Operand),
    Convert(Operand),
}

#[derive(Debug, Clone)]
pub enum StepKind {
    Set(LocalId, Value),
    SetGlobal(usize, Operand),
    Checked { op: Binary, left: Operand, right: Operand, into: LocalId, failed: LocalId },
    Read(LocalId),
}

#[derive(Debug, Clone)]
pub struct Step {
    pub kind: StepKind,
    pub span: Span,
}

#[derive(Debug, Clone)]
pub enum End {
    Goto(BlockId),
    Branch(Operand, BlockId, BlockId),
    Call { func: FuncId, args: Vec<Operand>, into: Option<LocalId>, next: BlockId },
    Return(Option<Operand>),
    Raise { name: Name, message: Name },
    Never,
}

pub struct Block {
    pub steps: Vec<Step>,
    pub end: End,
    pub span: Span,
}

impl Block {
    pub fn next(&self) -> Vec<BlockId> {
        match &self.end {
            End::Goto(next) | End::Call { next, .. } => vec![*next],
            End::Branch(_, then, other) => vec![*then, *other],
            End::Return(_) | End::Raise { .. } | End::Never => Vec::new(),
        }
    }
}

pub struct Body {
    pub id: FuncId,
    pub locals: Vec<Local>,
    pub params: usize,
    pub result: Type,
    pub blocks: Vec<Block>,
}
