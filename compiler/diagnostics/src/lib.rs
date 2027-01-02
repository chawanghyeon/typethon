mod code;
mod json;
mod parts;
mod shown;

pub use code::Code;
pub use json::json;
pub use parts::{APART, Part, home_part, own_part};
pub use shown::shown;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Span {
    pub file: u32,
    pub start: u32,
    pub end: u32,
}

impl Span {
    pub fn in_program(self) -> bool {
        self.file == 0
    }

    pub fn to(self, last: Self) -> Self {
        Self { end: last.end, ..self }
    }

    pub fn at_end(self) -> Self {
        Self { start: self.end, ..self }
    }

    pub fn at_start(self) -> Self {
        Self { end: self.start, ..self }
    }
}

pub fn small(n: usize) -> u32 {
    u32::try_from(n).unwrap_or(u32::MAX)
}

pub fn large(n: u32) -> usize {
    usize::try_from(n).unwrap_or(usize::MAX)
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Applies {
    Safe,
    Unsafe,
    Shown,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Edit {
    pub span: Span,
    pub text: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Fix {
    pub message: String,
    pub applies: Applies,
    pub edits: Vec<Edit>,
}

impl Fix {
    pub fn help(message: impl Into<String>) -> Self {
        Self { message: message.into(), applies: Applies::Shown, edits: Vec::new() }
    }

    pub fn safe(message: impl Into<String>, edits: Vec<Edit>) -> Self {
        Self { message: message.into(), applies: Applies::Safe, edits }
    }

    pub fn unsafe_one(message: impl Into<String>, edits: Vec<Edit>) -> Self {
        Self { message: message.into(), applies: Applies::Unsafe, edits }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Diagnostic {
    pub code: Code,
    pub span: Span,
    pub message: String,
    pub notes: Vec<(Span, String)>,
    pub fix: Option<Fix>,
}

impl Diagnostic {
    pub fn new(code: Code, span: Span, message: impl Into<String>) -> Self {
        Self { code, span, message: message.into(), notes: Vec::new(), fix: None }
    }

    #[must_use]
    pub fn with(mut self, fix: Fix) -> Self {
        self.fix = Some(fix);
        self
    }

    #[must_use]
    pub fn noted(mut self, span: Span, message: impl Into<String>) -> Self {
        self.notes.push((span, message.into()));
        self
    }
}

pub struct Source {
    pub path: String,
    pub text: String,
    pub parts: Vec<Part>,
}

#[derive(Default)]
pub struct Sources(pub Vec<Source>);

impl Sources {
    pub fn text(&self, span: Span) -> &str {
        let text = self.0.get(large(span.file)).map_or("", |source| source.text.as_str());
        text.get(large(span.start)..large(span.end).min(text.len())).unwrap_or("")
    }

    fn line_start(&self, span: Span) -> Span {
        let before = self.text(Span { start: 0, end: span.start, ..span });
        let start = before.rfind('\n').map_or(0, |at| at + 1);
        Span { start: small(start), end: span.start, ..span }
    }

    pub fn indent(&self, span: Span) -> Option<&str> {
        Some(self.text(self.line_start(span))).filter(|before| before.trim().is_empty())
    }

    pub fn line_end(&self, span: Span) -> Span {
        let after = self.text(Span { start: span.end, end: u32::MAX, ..span });
        let long = after.find('\n').unwrap_or(after.len());
        Span { end: span.end + small(long), ..span }.at_end()
    }

    pub fn whole_lines(&self, span: Span) -> Span {
        let (start, end) = (self.line_start(span).start, self.line_end(span).end);
        Span { start, end: end + 1, ..span }
    }

    pub fn taken_out(&self, stmt: Span, is_alone: bool) -> Edit {
        let after = self.text(stmt.at_end().to(self.line_end(stmt))).trim_start();
        let shares = self.indent(stmt).is_none() || !(after.is_empty() || after.starts_with('#'));
        if shares || is_alone {
            return Edit { span: stmt, text: "pass".to_owned() };
        }
        Edit { span: self.whole_lines(stmt), text: String::new() }
    }

    pub fn place(&self, span: Span) -> (&str, usize) {
        self.0.get(large(span.file)).map_or(("", 1), |source| {
            let (path, text, span) = source.written(span);
            let before = text.get(..large(span.start)).unwrap_or(text);
            (path, before.matches('\n').count() + 1)
        })
    }
}
