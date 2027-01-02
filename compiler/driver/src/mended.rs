use std::collections::{BTreeMap, BTreeSet};
use std::ops::Range;

use diagnostics::{Applies, Code, Diagnostic, Edit, large};
use syntax::Files;

use crate::Home;
use crate::front::{self, Kind};
use crate::project::{Kept, joined};

const ROUNDS: usize = 50;
const SAID_ONCE: [&str; 5] = [": ", " -> ", "inout[", "own[", "borrow["];

type Place<'a> = (u32, u32, &'a str);

fn places(found: &Diagnostic) -> Vec<Place<'_>> {
    let edits = found.fix.iter().flat_map(|fix| &fix.edits);
    edits.map(|edit: &Edit| (edit.span.start, edit.span.end, edit.text.as_str())).collect()
}

fn is_once(text: &str) -> bool {
    [", ", ": ", " -> "].iter().any(|start| text.starts_with(start))
        || text.ends_with('\n')
        || text.ends_with("; ")
}

fn clash(a: &Place, b: &Place) -> bool {
    let said = |place: &Place| SAID_ONCE.iter().any(|start| place.2.starts_with(start));
    let both = (a.0, a.1) == (b.0, b.1) && said(a) && said(b);
    (a.0 < b.1 && b.0 < a.1) || (both && !(a == b && is_once(a.2)))
}

fn fitting<'a>(found: &[&'a Diagnostic]) -> Vec<&'a Diagnostic> {
    let mut taken: Vec<Place> = Vec::new();
    let mut made: BTreeSet<Vec<Place>> = BTreeSet::new();
    let mut used = Vec::new();
    for error in found {
        let places = places(error);
        let is_made = made.contains(&places);
        if !is_made && places.iter().any(|place| taken.iter().any(|other| clash(place, other))) {
            continue;
        }
        taken.extend(&places);
        made.insert(places);
        used.push(*error);
    }
    used
}

fn chosen<'a>(used: &[&'a Diagnostic]) -> Vec<Place<'a>> {
    let mut made: BTreeSet<Vec<Place>> = BTreeSet::new();
    let mut all: Vec<Place> = Vec::new();
    for error in used {
        let places = places(error);
        if made.insert(places.clone()) {
            let new = |place: &Place| !(is_once(place.2) && all.contains(place));
            all.extend(places.into_iter().filter(new).collect::<Vec<_>>());
        }
    }
    all.sort_by_key(|(start, end, text)| (*start, *end, !text.starts_with("from __future__ ")));
    all
}

fn piece(text: &str, all: &[Place], range: Range<usize>) -> String {
    let mut out = String::new();
    let mut from = range.start;
    for (start, end, new) in all {
        out.push_str(text.get(from..large(*start)).unwrap_or(""));
        out.push_str(new);
        from = large(*end).max(from);
    }
    out + text.get(from..range.end).unwrap_or("")
}

fn written(text: &str, used: &[&Diagnostic]) -> String {
    piece(text, &chosen(used), 0..text.len())
}

fn rewritten(files: &Files, used: &[&Diagnostic], kept: &mut Kept) {
    let all = chosen(used);
    let long = files.text.len();
    let mut made = Kept::new();
    for part in &files.parts {
        let (start, end) = (large(part.start), large(part.end));
        let is_in = |place: &&Place| {
            let at = large(place.0);
            start <= at && (at < end || end == long)
        };
        let own: Vec<Place> = all.iter().filter(is_in).copied().collect();
        *made.entry(part.path.clone()).or_default() += &piece(&files.text, &own, start..end);
    }
    kept.extend(made);
}

fn readable<'a>(text: &str, used: &[&'a Diagnostic]) -> Vec<&'a Diagnostic> {
    let breaks = |used: &[&Diagnostic]| syntax::read(0, &written(text, used)).is_err();
    if used.is_empty() || syntax::read(0, text).is_err() || !breaks(used) {
        return used.to_vec();
    }
    if used.len() == 1 {
        return Vec::new();
    }
    let (first, second) = used.split_at(used.len() / 2);
    let first = readable(text, first);
    let both = [first.clone(), readable(text, second)].concat();
    if breaks(&both) { first } else { both }
}

fn round<'a>(text: &str, found: &'a [Diagnostic], most: Applies) -> Vec<&'a Diagnostic> {
    let is_allowed = |error: &&Diagnostic| {
        let fix = error.fix.as_ref().filter(|fix| !fix.edits.is_empty());
        fix.is_some_and(|fix| {
            let is_own = fix.edits.iter().all(|edit| edit.span.in_program());
            is_own && (fix.applies == Applies::Safe || fix.applies == most)
        })
    };
    let is_guess = |error: &Diagnostic| {
        error.code == Code::MissingAnnotation
            && error.fix.as_ref().is_some_and(|fix| fix.applies == Applies::Unsafe)
    };
    let all: Vec<&Diagnostic> = found.iter().filter(is_allowed).collect();
    let (late, sooner): (Vec<&Diagnostic>, Vec<&Diagnostic>) =
        all.into_iter().partition(|error| is_guess(error));
    readable(text, &fitting(if sooner.is_empty() { &late } else { &sooner }))
}

pub fn mended_files(
    home: &Home,
    (path, text): (&str, &str),
    kind: Kind,
    most: Applies,
) -> (BTreeMap<String, String>, usize) {
    let mut kept = Kept::new();
    let mut count = 0;
    for _ in 0..ROUNDS {
        let files = joined((path, text), &kept, kind);
        let mut sources = home.sources(&files);
        let Err(found) = front::stages(home, (&mut sources, &files), kind) else {
            break;
        };
        let used = round(&files.text, &found, most);
        if used.is_empty() {
            break;
        }
        rewritten(&files, &used, &mut kept);
        count += used.len();
    }
    (kept, count)
}

pub fn mended(home: &Home, (path, text): (&str, &str), kind: Kind, most: Applies) -> (String, usize) {
    let (mut kept, count) = mended_files(home, (path, text), kind, most);
    (kept.remove(path).unwrap_or_else(|| text.to_owned()), count)
}
