use std::collections::{BTreeMap, BTreeSet};
use std::ops::Index;

use syntax::diagnostics::{Edit, Fix, Span, large, small};
use syntax::{Binary, Compare, Literal, Name, Unary};

use crate::{ClassId, Classes, FuncId, Mode, Signature, Type};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct LocalId(pub u32);

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Hold {
    Own,
    Lent,
    Ref,
}

#[derive(Debug, Clone)]
pub struct Local {
    pub name: Name,
    pub kind: Type,
    pub span: Span,
    pub hold: Hold,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct ExprId(u32);

#[derive(Debug, Clone)]
pub enum ExprKind {
    Literal(Literal),
    Local(LocalId),
    Global(usize),
    Field(ExprId, usize),
    Member(ExprId),
    Binary(Binary, ExprId, ExprId),
    Unary(Unary, ExprId),
    Compare(Compare, ExprId, ExprId),
    And(ExprId, ExprId),
    Or(ExprId, ExprId),
    Choice(ExprId, ExprId, ExprId),
    Set(LocalId, ExprId, ExprId),
    Then(Vec<ExprId>),
    Block(Vec<Stmt>, ExprId),
    Convert(ExprId),
    Call(FuncId, Vec<ExprId>),
    Virtual(FuncId, Vec<ExprId>),
    Make(Vec<ExprId>),
    Into(ExprId),
    Is(ExprId, Vec<Type>),
    IsClass(ExprId, ClassId),
    Copy(ExprId),
    Take(ExprId),
    Refer(ExprId, Mode),
    Lend(ExprId),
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
pub struct Handler {
    pub classes: Vec<ClassId>,
    pub caught: LocalId,
    pub body: Vec<Stmt>,
}

#[derive(Debug, Clone)]
pub enum StmtKind {
    Expr(ExprId),
    Set(LocalId, ExprId),
    Refer(LocalId, ExprId),
    Store(ExprId, ExprId),
    Return(Option<ExprId>),
    If(ExprId, Vec<Stmt>, Vec<Stmt>),
    Enters,
    While(ExprId, Vec<Stmt>, Vec<Stmt>),
    For(Range, Vec<Stmt>, Vec<Stmt>),
    Try(Vec<Stmt>, Vec<Handler>, Vec<Stmt>),
    Finally(Vec<Stmt>, Vec<Stmt>),
    Raise(ExprId),
    RaiseAgain(LocalId),
    Delete(LocalId),
    Yield(Option<ExprId>, Option<LocalId>),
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

    pub fn turn(&mut self, id: ExprId, kind: ExprKind) {
        self.0[large(id.0)].kind = kind;
    }

    pub fn exprs(&self) -> &[Expr] {
        &self.0
    }

    pub fn exprs_mut(&mut self) -> &mut [Expr] {
        &mut self.0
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
    pub params: Vec<Mode>,
    pub result: Type,
    pub gives: Option<Type>,
    pub stops: Vec<(ClassId, FuncId)>,
    pub lends: bool,
    pub makes: Option<LocalId>,
    pub tree: Tree,
    pub body: Vec<Stmt>,
}

pub struct Value {
    pub name: Name,
    pub start: Option<Literal>,
    pub kind: Type,
    pub changes: bool,
    pub is_library: bool,
    pub span: Span,
}

#[derive(Debug, Clone, Copy)]
pub struct Fails {
    pub too_big: FuncId,
    pub int_by_zero: FuncId,
    pub modulo_by_zero: FuncId,
    pub float_by_zero: FuncId,
    pub too_deep: FuncId,
    pub too_early: FuncId,
    pub closed: FuncId,
    pub last_words: FuncId,
}

#[derive(Default)]
pub struct Ends {
    pub order: Vec<(usize, bool)>,
    pub reads: bool,
    pub early: BTreeSet<FuncId>,
}

pub struct Program {
    pub signatures: Vec<Signature>,
    pub functions: Vec<Function>,
    pub classes: Classes,
    pub values: Vec<Value>,
    pub entry: Option<FuncId>,
    pub starts: Option<FuncId>,
    pub ends: Ends,
    pub fails: Fails,
    pub runs_last: Option<FuncId>,
    pub error: Type,
    pub offered: Offered,
    pub copied: Copied,
    pub owned: BTreeMap<(FuncId, usize), Fix>,
}

#[derive(Debug, Clone, Default)]
pub struct Offered {
    pub to_python: bool,
    pub functions: Vec<FuncId>,
    pub given: Vec<FuncId>,
    pub left: Vec<Name>,
    pub calls: [Option<FuncId>; 8],
}

#[derive(Debug, Clone, Default)]
pub struct Copied {
    pub call: String,
    pub home: Name,
    pub plain: BTreeSet<ClassId>,
    pub ending: BTreeSet<ClassId>,
    pub import: Option<Edit>,
}

impl Copied {
    pub fn text(&self, of: &Type, text: &str) -> String {
        match of {
            Type::Str => format!("str({text})"),
            _ if of.class().is_some_and(|class| self.plain.contains(&class)) => format!("{text}.copy()"),
            _ => format!("{}({text})", self.call),
        }
    }

    pub fn ends(&self, of: &Type) -> bool {
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().any(|one| self.ends(one)),
            _ => of.class().is_some_and(|class| self.ending.contains(&class)),
        }
    }

    pub fn fix(&self, (of, text): (&Type, &str), span: Span, verb: &str) -> Fix {
        if self.ends(of) {
            return Fix::help(
                "hand it over where it is used last, as a copy would run its `__del__` once more",
            );
        }
        let copied = self.text(of, text);
        let import = self.import.clone().filter(|_| copied.starts_with(&self.call));
        let edits = [Edit { span, text: copied.clone() }].into_iter().chain(import).collect();
        Fix::unsafe_one(format!("{verb}: `{copied}`"), edits)
    }
}
