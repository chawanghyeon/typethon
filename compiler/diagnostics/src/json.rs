use std::fmt::Write;

use crate::shown::place;
use crate::{Applies, Diagnostic, Edit, Fix, Source, Sources, Span, large};

fn quoted(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        let _ = match c {
            '"' | '\\' => write!(out, "\\{c}"),
            '\n' => write!(out, "\\n"),
            c if c < ' ' => write!(out, "\\u{:04x}", u32::from(c)),
            c => write!(out, "{c}"),
        };
    }
    out + "\""
}

fn path(sources: &Sources, span: Span) -> String {
    quoted(sources.0.get(large(span.file)).map_or("", |source| source.path.as_str()))
}

fn spanned(sources: &Sources, span: Span) -> String {
    let at = |source: &Source, span: Span| {
        let place = place(source, span);
        format!("{{\"line\": {}, \"column\": {}}}", place.number, place.column)
    };
    let source = sources.0.get(large(span.file));
    let of = |span: Span| source.map_or_else(|| "null".to_owned(), |source| at(source, span));
    format!("\"start\": {}, \"end\": {}", of(span.at_start()), of(span.at_end()))
}

fn listed(items: impl Iterator<Item = String>) -> String {
    format!("[{}]", items.collect::<Vec<_>>().join(", "))
}

fn fix(sources: &Sources, fix: &Fix) -> String {
    let applies = match fix.applies {
        Applies::Safe => "safe",
        Applies::Unsafe => "unsafe",
        Applies::Shown => "display",
    };
    let edit = |edit: &Edit| {
        let file = path(sources, edit.span);
        format!("{{\"file\": {file}, {}, \"content\": {}}}", spanned(sources, edit.span), quoted(&edit.text))
    };
    let edits = listed(fix.edits.iter().map(edit));
    format!("{{\"message\": {}, \"applicability\": \"{applies}\", \"edits\": {edits}}}", quoted(&fix.message))
}

fn one(sources: &Sources, found: &Diagnostic) -> String {
    let note = |(span, text): &(Span, String)| {
        format!(
            "{{\"message\": {}, \"file\": {}, {}}}",
            quoted(text),
            path(sources, *span),
            spanned(sources, *span)
        )
    };
    format!(
        "  {{\"code\": \"{}\", \"message\": {}, \"file\": {}, {}, \"notes\": {}, \"fix\": {}}}",
        found.code,
        quoted(&found.message),
        path(sources, found.span),
        spanned(sources, found.span),
        listed(found.notes.iter().map(note)),
        found.fix.as_ref().map_or_else(|| "null".to_owned(), |one| fix(sources, one)),
    )
}

pub fn json(found: &[Diagnostic], sources: &Sources) -> String {
    let all: Vec<String> = found.iter().map(|error| one(sources, error)).collect();
    format!("[\n{}\n]\n", all.join(",\n"))
}
