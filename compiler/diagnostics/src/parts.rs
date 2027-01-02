use crate::{Diagnostic, Source, Span};

pub const APART: char = '\u{1f}';

#[derive(Debug, Clone)]
pub struct Part {
    pub path: String,
    pub text: String,
    pub start: u32,
    pub end: u32,
    pub from: u32,
}

pub fn home_part(name: &str) -> &str {
    name.split_once(APART).map_or("__main__", |(home, _)| home)
}

pub fn own_part(name: &str) -> &str {
    name.rsplit(APART).next().unwrap_or(name)
}

fn without_homes(text: &str) -> String {
    let mut out = String::new();
    for (at, piece) in text.split(APART).enumerate() {
        if at > 0 {
            let is_word = |c: char| c.is_alphanumeric() || c == '_' || c == '.';
            out.truncate(out.trim_end_matches(is_word).len());
        }
        out.push_str(piece);
    }
    out
}

impl Diagnostic {
    pub fn named_as_written(&mut self) {
        let fix = self.fix.iter_mut();
        let told = fix.flat_map(|fix| {
            fix.edits.iter_mut().map(|edit| &mut edit.text).chain(std::iter::once(&mut fix.message))
        });
        let notes = self.notes.iter_mut().map(|(_, text)| text);
        for text in told.chain(notes).chain(std::iter::once(&mut self.message)) {
            if text.contains(APART) {
                *text = without_homes(text);
            }
        }
    }
}

impl Source {
    pub fn written(&self, span: Span) -> (&str, &str, Span) {
        let Some(part) = self.parts.iter().rev().find(|part| part.start <= span.start) else {
            return (&self.path, &self.text, span);
        };
        let moved = |at: u32| at.min(part.end) - part.start + part.from;
        let end = moved(span.end.max(span.start));
        (&part.path, &part.text, Span { start: moved(span.start), end, ..span })
    }
}
