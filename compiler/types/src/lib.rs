mod kind;
mod typed;

pub use kind::{FuncId, ParamType, Signature, Type};
pub use syntax;
pub use typed::{
    Error, Expr, ExprId, ExprKind, Function, Limit, Local, LocalId, Program, Range, Stmt, StmtKind, Tree,
    Value,
};
