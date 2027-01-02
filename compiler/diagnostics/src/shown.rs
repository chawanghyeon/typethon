use std::fmt::Write;

use crate::{Applies, Diagnostic, Source, Sources, Span, large};

pub(crate) struct Place<'a> {
    pub(crate) path: &'a str,
    pub(crate) number: usize,
    pub(crate) column: usize,
    line: &'a str,
    before: &'a str,
    marked: &'a str,
}

pub(crate) fn place(source: &Source, span: Span) -> Place<'_> {
    let (path, text, span) = source.written(span);
    let start = large(span.start).min(text.len());
    let end = large(span.end).min(text.len());
    let head = text.get(..start).unwrap_or("");
    let from = head.rfind('\n').map_or(0, |at| at + 1);
    let rest = text.get(from..).unwrap_or("");
    let line = rest.split('\n').next().unwrap_or("").trim_end_matches('\r');
    let first = start - from;
    let last = (end - from).min(line.len()).max(first);
    let before = line.get(..first).unwrap_or(line);
    Place {
        path,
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

type Label<'a> = (Place<'a>, char, &'a str);

fn snippet(out: &mut String, labels: &[Label], gutter: usize) {
    let mut numbers: Vec<usize> = labels.iter().map(|(at, ..)| at.number).collect();
    numbers.sort_unstable();
    numbers.dedup();
    let _ = writeln!(out, "{:gutter$} |", "");
    for number in numbers {
        for (index, (at, mark, text)) in labels.iter().filter(|(at, ..)| at.number == number).enumerate() {
            if index == 0 {
                let line = at.line.replace('\t', "    ");
                let _ = writeln!(out, "{}", format!("{number:>gutter$} | {line}").trim_end());
            }
            let marks = mark.to_string().repeat(width(at.marked).max(1));
            let shown = format!("{}{marks} {text}", " ".repeat(width(at.before)));
            let _ = writeln!(out, "{:gutter$} | {}", "", shown.trim_end());
        }
    }
}

fn block(found: &Diagnostic, sources: &Sources) -> String {
    let mut out = format!("error[{}]: {}\n", found.code, found.message);
    let mut files: Vec<Vec<Label>> = Vec::new();
    let notes = found.notes.iter().map(|(span, text)| (*span, '-', text.as_str()));
    for (span, mark, text) in std::iter::once((found.span, '^', "")).chain(notes) {
        let Some(source) = sources.0.get(large(span.file)) else { continue };
        let label = (place(source, span), mark, text);
        match files.iter_mut().find(|labels| labels[0].0.path == label.0.path) {
            Some(labels) => labels.push(label),
            None => files.push(vec![label]),
        }
    }
    let widest = files.iter().flatten().map(|(at, ..)| at.number).max();
    let gutter = widest.unwrap_or(0).to_string().len();
    for (index, labels) in files.iter().enumerate() {
        let (at, ..) = &labels[0];
        let arrow = if index == 0 { "-->" } else { ":::" };
        let path = at.path;
        let _ = writeln!(out, "{:gutter$}{arrow} {path}:{}:{}", "", at.number, at.column);
        snippet(&mut out, labels, gutter);
    }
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
