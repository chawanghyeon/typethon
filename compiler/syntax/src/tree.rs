use std::collections::BTreeMap;
use std::ops::Index;
use std::sync::Arc;

use diagnostics::{APART, Span, large, small};

pub type Name = Arc<str>;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct ExprId(u32);

#[derive(Debug, Clone, PartialEq)]
pub enum Literal {
    None,
    Bool(bool),
    Int(i64),
    HugeInt,
    Float(f64),
    Str(Name),
    Bytes(Arc<[u8]>),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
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

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Unary {
    Neg,
    Pos,
    Invert,
    Not,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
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
    pub word: Option<ExprId>,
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

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Many {
    List,
    Set,
    Dict,
    Each,
}

#[derive(Debug, Clone)]
pub struct Over {
    pub target: ExprId,
    pub items: ExprId,
    pub tests: Vec<ExprId>,
    pub is_async: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Shown {
    Plain,
    Str,
    Repr,
    Ascii,
}

#[derive(Debug, Clone)]
pub enum Piece {
    Text(Name),
    Value { value: ExprId, shown: Shown, spec: Vec<Piece>, before: Option<Name> },
}

#[derive(Debug, Clone)]
pub struct Package {
    pub load: Name,
    pub module: Name,
    pub part: Option<Name>,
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
    Slice([Option<ExprId>; 3]),
    List(Vec<ExprId>),
    Tuple(Vec<ExprId>),
    Set(Vec<ExprId>),
    Dict(Vec<(Option<ExprId>, ExprId)>),
    Star(ExprId),
    Text(Vec<Piece>),
    Lambda(Box<Function>),
    Many { how: Many, made: ExprId, value: Option<ExprId>, over: Vec<Over> },
    Named(ExprId, ExprId),
    Await(ExprId),
    Yield(Option<ExprId>),
    YieldFrom(ExprId),
    Ellipsis,
    Half,
    Package(Box<Package>),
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
    Rest,
    Keyword,
    Named,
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
    pub decorators: Vec<ExprId>,
    pub vars: Vec<TypeVar>,
    pub is_async: bool,
    pub gives_self: bool,
}

impl Function {
    pub fn answer(&self) -> Option<ExprId> {
        match self.body.as_slice() {
            [Stmt { kind: StmtKind::Return(value), .. }] => *value,
            _ => None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct TypeVar {
    pub name: Name,
    pub bound: Option<ExprId>,
    pub default: Option<ExprId>,
}

#[derive(Debug, Clone)]
pub struct Class {
    pub name: Name,
    pub bases: Vec<ExprId>,
    pub keywords: Vec<Keyword>,
    pub decorators: Vec<ExprId>,
    pub vars: Vec<TypeVar>,
    pub body: Vec<Stmt>,
}

#[derive(Debug, Clone)]
pub struct Import {
    pub from: Option<Name>,
    pub level: u32,
    pub names: Vec<ImportName>,
}

#[derive(Debug, Clone)]
pub struct ImportName {
    pub name: Name,
    pub bound: Option<Name>,
    pub span: Span,
}

#[derive(Debug, Clone)]
pub struct Handler {
    pub class: Option<ExprId>,
    pub name: Option<Name>,
    pub body: Vec<Stmt>,
    pub span: Span,
}

#[derive(Debug, Clone)]
pub struct Try {
    pub body: Vec<Stmt>,
    pub handlers: Vec<Handler>,
    pub other: Vec<Stmt>,
    pub last: Vec<Stmt>,
    pub is_group: bool,
}

#[derive(Debug, Clone)]
pub struct Case {
    pub pattern: Pattern,
    pub guard: Option<ExprId>,
    pub body: Vec<Stmt>,
    pub span: Span,
}

#[derive(Debug, Clone)]
pub struct Pattern {
    pub kind: PatternKind,
    pub span: Span,
}

#[derive(Debug, Clone)]
pub enum PatternKind {
    Value(ExprId),
    Sequence(Vec<Pattern>),
    Star(Option<Name>),
    Mapping(Vec<(ExprId, Pattern)>, Option<Name>),
    Class { class: ExprId, args: Vec<Pattern>, named: Vec<(Name, Pattern)> },
    Or(Vec<Pattern>),
    Capture(Option<Name>, Option<Box<Pattern>>),
}

#[derive(Debug, Clone)]
pub struct Loop {
    pub body: Vec<Stmt>,
    pub other: Vec<Stmt>,
}

#[derive(Debug, Clone)]
pub enum StmtKind {
    Function(Function),
    Class(Class),
    Import(Import),
    Alias { name: Name, value: ExprId },
    With { items: Vec<(ExprId, Option<ExprId>)>, body: Vec<Stmt>, is_async: bool },
    Try(Try),
    Match(ExprId, Vec<Case>),
    Delete(Vec<ExprId>),
    Return(Option<ExprId>),
    Assign(Vec<ExprId>, ExprId),
    Annotated { target: ExprId, annotation: ExprId, value: Option<ExprId> },
    Augmented(ExprId, Binary, ExprId),
    For { target: ExprId, items: ExprId, inside: Loop, is_async: bool },
    While(ExprId, Loop),
    If { test: ExprId, then: Vec<Stmt>, other: Vec<Stmt> },
    Assert(ExprId, Option<ExprId>),
    Global(Vec<Name>),
    Nonlocal(Vec<Name>),
    Raise(Option<ExprId>, Option<ExprId>),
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

#[derive(Debug)]
pub struct Later {
    pub call: Call,
    pub decl: Function,
}

#[derive(Debug, Default)]
pub struct Exprs {
    all: Vec<Expr>,
    later: BTreeMap<ExprId, Later>,
}

impl Class {
    pub fn own_name(&self) -> Name {
        self.name.rsplit_once(['.', APART]).map_or_else(|| self.name.clone(), |(_, own)| own.into())
    }

    pub fn assigned<'a>(&'a self, exprs: &'a Exprs) -> impl Iterator<Item = (&'a Name, ExprId, Span)> {
        self.body.iter().filter_map(|stmt| match &stmt.kind {
            StmtKind::Assign(targets, value) if targets.len() == 1 => {
                exprs[targets[0]].name().map(|name| (name, *value, stmt.span))
            }
            _ => None,
        })
    }
}

impl Expr {
    pub fn name(&self) -> Option<&Name> {
        match &self.kind {
            ExprKind::Name(name) => Some(name),
            _ => None,
        }
    }
}

impl ExprId {
    pub(crate) fn at(self) -> usize {
        large(self.0)
    }
}

impl Stmt {
    pub fn blocks(&self) -> Vec<&[Stmt]> {
        match &self.kind {
            StmtKind::If { then, other, .. } => vec![then, other],
            StmtKind::For { inside, .. } | StmtKind::While(_, inside) => vec![&inside.body, &inside.other],
            StmtKind::With { body, .. } => vec![body],
            StmtKind::Match(_, cases) => cases.iter().map(|case| case.body.as_slice()).collect(),
            StmtKind::Try(tried) => {
                let handlers = tried.handlers.iter().map(|handler| handler.body.as_slice());
                std::iter::once(tried.body.as_slice())
                    .chain(handlers)
                    .chain([&*tried.other, &*tried.last])
                    .collect()
            }
            _ => Vec::new(),
        }
    }
}

impl Exprs {
    pub fn iter(&self) -> impl DoubleEndedIterator<Item = &Expr> {
        self.all.iter()
    }

    pub(crate) fn count(&self) -> usize {
        self.all.len()
    }

    pub(crate) fn since(&self, first: usize) -> impl Iterator<Item = ExprId> + use<> {
        (first..self.all.len()).map(|at| ExprId(small(at)))
    }

    pub fn later(&self, id: ExprId) -> Option<&Later> {
        self.later.get(&id)
    }

    pub(crate) fn made_later(&mut self, id: ExprId, later: Later) {
        self.later.insert(id, later);
    }

    pub(crate) fn swap(&mut self, id: ExprId, kind: ExprKind) -> ExprKind {
        std::mem::replace(&mut self.all[large(id.0)].kind, kind)
    }

    pub(crate) fn add(&mut self, kind: ExprKind, span: Span) -> ExprId {
        self.all.push(Expr { kind, span });
        ExprId(small(self.all.len() - 1))
    }
}

impl Index<ExprId> for Exprs {
    type Output = Expr;

    fn index(&self, id: ExprId) -> &Expr {
        &self.all[large(id.0)]
    }
}

pub struct Module {
    pub exprs: Exprs,
    pub body: Vec<Stmt>,
    pub span: Span,
}

impl Module {
    pub fn imports(&self) -> Vec<Name> {
        let mut found = Vec::new();
        for stmt in &self.body {
            if let StmtKind::Import(import) = &stmt.kind {
                match &import.from {
                    Some(from) => {
                        found.push(from.clone());
                        found.extend(import.names.iter().map(|one| format!("{from}.{}", one.name).into()));
                    }
                    None => found.extend(import.names.iter().map(|one| one.name.clone())),
                }
            }
        }
        found
    }
}
