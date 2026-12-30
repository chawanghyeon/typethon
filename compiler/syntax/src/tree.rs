use std::ops::Index;
use std::sync::Arc;

use diagnostics::{Span, large, small};

pub type Name = Arc<str>;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct ExprId(u32);

#[derive(Debug, Clone, PartialEq)]
pub enum Literal {
    None,
    Bool(bool),
    Int(i64),
    HugeInt,
    Float(f64),
    Str(Name),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Binary {
    Add,
    Sub,
    Mul,
    Div,
    FloorDiv,
    Mod,
    Pow,
    LeftShift,
    RightShift,
    BitAnd,
    BitOr,
    BitXor,
    MatMul,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Unary {
    Neg,
    Pos,
    Invert,
    Not,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Compare {
    Eq,
    NotEq,
    Less,
    LessEq,
    More,
    MoreEq,
    Is,
    IsNot,
    In,
    NotIn,
}

#[derive(Debug, Clone)]
pub struct Keyword {
    pub name: Option<Name>,
    pub value: ExprId,
    pub span: Span,
}

#[derive(Debug, Clone)]
pub struct Call {
    pub callee: ExprId,
    pub args: Vec<ExprId>,
    pub keywords: Vec<Keyword>,
}

#[derive(Debug, Clone)]
pub enum ExprKind {
    Literal(Literal),
    Name(Name),
    Binary(Binary, ExprId, ExprId),
    Unary(Unary, ExprId),
    And(Vec<ExprId>),
    Or(Vec<ExprId>),
    Compare(ExprId, Vec<(Compare, ExprId)>),
    Choice { test: ExprId, then: ExprId, other: ExprId },
    Call(Call),
    Attribute(ExprId, Name),
    Subscript(ExprId, ExprId),
    Ellipsis,
    Other(&'static str),
}

#[derive(Debug, Clone)]
pub struct Expr {
    pub kind: ExprKind,
    pub span: Span,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Passing {
    Position,
    Either,
    Keyword,
}

#[derive(Debug, Clone)]
pub struct Param {
    pub name: Name,
    pub span: Span,
    pub passing: Passing,
    pub annotation: Option<ExprId>,
    pub default: Option<ExprId>,
}

#[derive(Debug, Clone)]
pub struct Function {
    pub name: Name,
    pub signature_end: Span,
    pub params: Vec<Param>,
    pub result: Option<ExprId>,
    pub body: Vec<Stmt>,
}

#[derive(Debug, Clone)]
pub struct Loop {
    pub body: Vec<Stmt>,
    pub other: Vec<Stmt>,
}

#[derive(Debug, Clone)]
pub enum StmtKind {
    Function(Function),
    Return(Option<ExprId>),
    Assign(Vec<ExprId>, ExprId),
    Annotated { target: ExprId, annotation: ExprId, value: Option<ExprId> },
    Augmented(ExprId, Binary, ExprId),
    For { target: ExprId, items: ExprId, inside: Loop },
    While(ExprId, Loop),
    If { test: ExprId, then: Vec<Stmt>, other: Vec<Stmt> },
    Assert(ExprId, Option<ExprId>),
    Global(Vec<Name>),
    Raise(Option<ExprId>),
    Expr(ExprId),
    Pass,
    Break,
    Continue,
    Other(&'static str),
}

#[derive(Debug, Clone)]
pub struct Stmt {
    pub kind: StmtKind,
    pub span: Span,
}

#[derive(Debug, Default)]
pub struct Exprs(Vec<Expr>);

impl Exprs {
    pub(crate) fn add(&mut self, kind: ExprKind, span: Span) -> ExprId {
        self.0.push(Expr { kind, span });
        ExprId(small(self.0.len() - 1))
    }
}

impl Index<ExprId> for Exprs {
    type Output = Expr;

    fn index(&self, id: ExprId) -> &Expr {
        &self.0[large(id.0)]
    }
}

pub struct Module {
    pub exprs: Exprs,
    pub body: Vec<Stmt>,
    pub span: Span,
}
