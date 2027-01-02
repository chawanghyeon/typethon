mod around;
mod decided;
mod declared;
mod decorated;
mod docs;
mod exprs;
mod files;
mod given;
mod hoisted;
mod imported;
mod made;
mod nested;
mod own_names;
mod packages;
mod patterns;
mod shared;
mod stmts;
mod templates;
mod tree;
mod updates;

pub use decided::Around;
pub use decorated::{decorator_name, root_name};
pub use diagnostics;
pub use files::{Files, Found};
pub use imported::FORMS;
pub use tree::{
    Binary, Call, Case, Class, Compare, Expr, ExprId, ExprKind, Exprs, Function, Handler, Import, ImportName,
    Keyword, Literal, Loop, Many, Module, Name, Over, Package, Param, Passing, Pattern, PatternKind, Piece,
    Shown, Stmt, StmtKind, Try, TypeVar, Unary,
};

use diagnostics::{Code, Diagnostic, Span};
use ruff_python_ast as py;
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

fn parsed(file: u32, text: &str) -> Result<py::ModModule, Diagnostic> {
    let parsed = ruff_python_parser::parse_module(text)
        .map_err(|e| Diagnostic::new(Code::InvalidSyntax, span(file, e.location), e.error.to_string()))?;
    Ok(parsed.into_syntax())
}

pub fn read_around(file: u32, text: &str, around: &Around) -> Result<Module, Vec<Diagnostic>> {
    let mut whole = parsed(file, text).map_err(|error| vec![error])?;
    if let Some(files) = around.files.filter(|_| file == 0) {
        let errors = files::linked(files, text, &mut whole.body);
        if !errors.is_empty() {
            return Err(errors);
        }
    }
    decided::decided(&mut whole.body, around);
    if file == 0 {
        declared::declared(&mut whole.body);
        hoisted::hoisted(text, &mut whole.body);
        templates::expanded(&mut whole.body);
    }
    Ok(made(file, text, &whole))
}

pub fn read(file: u32, text: &str) -> Result<Module, Diagnostic> {
    parsed(file, text).map(|whole| made(file, text, &whole))
}

fn made(file: u32, text: &str, whole: &py::ModModule) -> Module {
    let mut reader = Reader {
        file,
        text,
        exprs: Exprs::default(),
        is_inside: false,
        is_quoted: false,
        defaults: Vec::new(),
        private: None,
        nesting: nested::Nesting::default(),
        imported: imported::Imported::of(&whole.body),
    };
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
    Module { exprs: reader.exprs, body, span }
}
