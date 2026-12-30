mod exprs;
mod stmts;
mod tree;

pub use diagnostics;
pub use tree::{
    Binary, Call, Compare, Expr, ExprId, ExprKind, Exprs, Function, Keyword, Literal, Loop, Module, Name,
    Param, Passing, Stmt, StmtKind, Unary,
};

use diagnostics::{Code, Diagnostic, Span};
use ruff_text_size::{Ranged, TextRange};

pub(crate) struct Reader {
    file: u32,
    exprs: Exprs,
}

impl Reader {
    pub(crate) fn span(&self, of: &impl Ranged) -> Span {
        span(self.file, of.range())
    }
}

fn span(file: u32, range: TextRange) -> Span {
    Span { file, start: range.start().to_u32(), end: range.end().to_u32() }
}

pub fn read(file: u32, text: &str) -> Result<Module, Diagnostic> {
    let parsed = ruff_python_parser::parse_module(text)
        .map_err(|e| Diagnostic::new(Code::InvalidSyntax, span(file, e.location), e.error.to_string()))?;
    let mut reader = Reader { file, exprs: Exprs::default() };
    let whole = parsed.syntax();
    let body = reader.block(&whole.body);
    let span = reader.span(whole);
    Ok(Module { exprs: reader.exprs, body, span })
}
