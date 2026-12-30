use std::ops::Index;

use syntax::diagnostics::{Span, large, small};
use syntax::{Binary, Compare, Literal, Name, Unary};

use crate::{FuncId, Signature, Type};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct LocalId(pub u32);

#[derive(Debug, Clone)]
pub struct Local {
    pub name: Name,
    pub kind: Type,
    pub span: Span,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct ExprId(u32);

#[derive(Debug, Clone)]
pub enum ExprKind {
    Literal(Literal),
    Local(LocalId),
    Global(usize),
    Binary(Binary, ExprId, ExprId),
    Unary(Unary, ExprId),
    Compare(Compare, ExprId, ExprId),
    And(ExprId, ExprId),
    Or(ExprId, ExprId),
    Choice(ExprId, ExprId, ExprId),
    Set(LocalId, ExprId, ExprId),
    Then(Vec<ExprId>),
    Convert(ExprId),
    Call(FuncId, Vec<ExprId>),
}

#[derive(Debug, Clone)]
pub struct Expr {
    pub kind: ExprKind,
    pub of: Type,
    pub span: Span,
}

#[derive(Debug, Clone, Copy)]
pub enum Limit {
    Stop { at: ExprId, up: bool },
    Count(ExprId),
}

#[derive(Debug, Clone)]
pub struct Range {
    pub target: LocalId,
    pub start: ExprId,
    pub step: ExprId,
    pub limit: Limit,
}

#[derive(Debug, Clone)]
pub struct Error {
    pub name: Name,
    pub message: Name,
}

#[derive(Debug, Clone)]
pub enum StmtKind {
    Expr(ExprId),
    Set(LocalId, ExprId),
    SetGlobal(usize, ExprId),
    Return(Option<ExprId>),
    If(ExprId, Vec<Stmt>, Vec<Stmt>),
    While(ExprId, Vec<Stmt>, Vec<Stmt>),
    For(Range, Vec<Stmt>, Vec<Stmt>),
    Raise(Error),
    Break,
    Continue,
}

#[derive(Debug, Clone)]
pub struct Stmt {
    pub kind: StmtKind,
    pub span: Span,
}

#[derive(Debug, Default)]
pub struct Tree(Vec<Expr>);

impl Tree {
    pub fn add(&mut self, kind: ExprKind, of: Type, span: Span) -> ExprId {
        self.0.push(Expr { kind, of, span });
        ExprId(small(self.0.len() - 1))
    }
}

impl Index<ExprId> for Tree {
    type Output = Expr;

    fn index(&self, id: ExprId) -> &Expr {
        &self.0[large(id.0)]
    }
}

pub struct Function {
    pub id: FuncId,
    pub locals: Vec<Local>,
    pub params: usize,
    pub result: Type,
    pub tree: Tree,
    pub body: Vec<Stmt>,
}

pub struct Value {
    pub name: Name,
    pub start: Literal,
    pub kind: Type,
    pub changes: bool,
}

pub struct Program {
    pub signatures: Vec<Signature>,
    pub functions: Vec<Function>,
    pub values: Vec<Value>,
    pub entry: Option<FuncId>,
    pub own: usize,
}
