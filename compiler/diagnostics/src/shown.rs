use std::fmt::Write;

use crate::{Applies, Diagnostic, Source, Sources, Span, large};

struct Place<'a> {
    number: usize,
    column: usize,
    line: &'a str,
    before: &'a str,
    marked: &'a str,
}

fn place(source: &Source, span: Span) -> Place<'_> {
    let start = large(span.start).min(source.text.len());
    let end = large(span.end).min(source.text.len());
    let head = source.text.get(..start).unwrap_or("");
    let from = head.rfind('\n').map_or(0, |at| at + 1);
    let rest = source.text.get(from..).unwrap_or("");
    let line = rest.split('\n').next().unwrap_or("").trim_end_matches('\r');
    let first = start - from;
    let last = (end - from).min(line.len()).max(first);
    let before = line.get(..first).unwrap_or(line);
    Place {
        number: head.matches('\n').count() + 1,
        column: before.chars().count() + 1,
        line,
        before,
        marked: line.get(first..last).unwrap_or(""),
    }
}

const WIDE: [(char, char); 8] = [
    ('\u{1100}', '\u{115f}'),
    ('\u{2e80}', '\u{a4cf}'),
    ('\u{a960}', '\u{a97c}'),
    ('\u{ac00}', '\u{d7a3}'),
    ('\u{f900}', '\u{faff}'),
    ('\u{fe30}', '\u{fe6f}'),
    ('\u{ff00}', '\u{ff60}'),
    ('\u{1f300}', '\u{1faff}'),
];

fn width(text: &str) -> usize {
    text.chars()
        .map(|c| match c {
            '\t' => 4,
            c if WIDE.iter().any(|(first, last)| (*first..=*last).contains(&c)) => 2,
            _ => 1,
        })
        .sum()
}

fn block(found: &Diagnostic, sources: &Sources) -> String {
    let mut out = format!("error[{}]: {}\n", found.code, found.message);
    let Some(source) = sources.0.get(large(found.span.file)) else {
        return out;
    };
    let at = place(source, found.span);
    let gutter = at.number.to_string().len();
    let line = at.line.replace('\t', "    ");
    let marks = format!("{}{}", " ".repeat(width(at.before)), "^".repeat(width(at.marked).max(1)));
    let _ = writeln!(out, "{:gutter$}--> {}:{}:{}", "", source.path, at.number, at.column);
    let _ = writeln!(out, "{:gutter$} |", "");
    let _ = writeln!(out, "{}", format!("{} | {line}", at.number).trim_end());
    let _ = writeln!(out, "{:gutter$} | {marks}", "");
    if let Some(fix) = &found.fix {
        let kind = match fix.applies {
            Applies::Safe => " (safe fix)",
            Applies::Unsafe => " (unsafe fix)",
            Applies::Shown => "",
        };
        let _ = writeln!(out, "{:gutter$} = help: {}{kind}", "", fix.message);
    }
    out
}

pub fn shown(found: &[Diagnostic], sources: &Sources) -> String {
    let blocks: Vec<String> = found.iter().map(|one| block(one, sources)).collect();
    let plural = if found.len() == 1 { "" } else { "s" };
    format!("{}\n{} error{plural}\n", blocks.join("\n"), found.len())
}
