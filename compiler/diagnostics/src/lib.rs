mod code;
mod json;
mod shown;

pub use code::Code;
pub use json::json;
pub use shown::shown;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Span {
    pub file: u32,
    pub start: u32,
    pub end: u32,
}

impl Span {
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
}

#[derive(Default)]
pub struct Sources(pub Vec<Source>);

impl Sources {
    pub fn text(&self, span: Span) -> &str {
        let text = self.0.get(large(span.file)).map_or("", |source| source.text.as_str());
        text.get(large(span.start)..large(span.end)).unwrap_or("")
    }

    pub fn line(&self, span: Span) -> usize {
        let whole = Span { start: 0, end: span.start, ..span };
        self.text(whole).matches('\n').count() + 1
    }
}
