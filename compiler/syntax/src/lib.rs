mod around;
mod decorated;
mod docs;
mod exprs;
mod given;
mod imported;
mod made;
mod nested;
mod packages;
mod patterns;
mod shared;
mod stmts;
mod tree;
mod updates;

pub use decorated::{decorator_name, root_name};
pub use diagnostics;
pub use imported::FORMS;
pub use tree::{
    Binary, Call, Case, Class, Compare, Expr, ExprId, ExprKind, Exprs, Function, Handler, Import, ImportName,
    Keyword, Literal, Loop, Many, Module, Name, Over, Package, Param, Passing, Pattern, PatternKind, Piece,
    Shown, Stmt, StmtKind, Try, TypeVar, Unary,
};

use diagnostics::{Code, Diagnostic, Span};
use ruff_text_size::{Ranged, TextRange};

pub(crate) struct Reader<'t> {
    file: u32,
    text: &'t str,
    exprs: Exprs,
    is_inside: bool,
    is_quoted: bool,
    defaults: Vec<Stmt>,
    private: Option<String>,
    nesting: nested::Nesting,
    imported: imported::Imported,
}

impl Reader<'_> {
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
    let mut reader = Reader {
        file,
        text,
        exprs: Exprs::default(),
        is_inside: false,
        is_quoted: false,
        defaults: Vec::new(),
        private: None,
        nesting: nested::Nesting::default(),
        imported: imported::Imported::of(&parsed.syntax().body),
    };
    let whole = parsed.syntax();
    let mut body = Vec::new();
    for stmt in &whole.body {
        let made = reader.block(std::slice::from_ref(stmt));
        body.append(&mut reader.defaults);
        body.append(&mut reader.nesting.lifted);
        body.extend(made);
    }
    reader.imported.place(&mut body);
    reader.name_nested();
    reader.docs_read(&body);
    reader.second_methods(&mut body);
    reader.properties_given(&mut body);
    reader.share_values(&mut body);
    if file == 0 {
        body = decorated::Decorated::new(&mut reader.exprs).applied(body);
    }
    let span = reader.span(whole);
    Ok(Module { exprs: reader.exprs, body, span })
}
