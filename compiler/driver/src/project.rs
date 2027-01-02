use std::collections::BTreeMap;
use std::path::{Component, Path, PathBuf};

use diagnostics::{Diagnostic, Edit, Sources, Span};
use syntax::{Files, Found};

use crate::front::Kind;

pub(crate) type Kept = BTreeMap<String, String>;

fn up(folder: &Path, count: usize) -> PathBuf {
    let mut shown = folder.to_path_buf();
    for _ in 0..count {
        let is_named = matches!(shown.components().next_back(), Some(Component::Normal(_)));
        if !(is_named && shown.pop()) {
            shown.push("..");
        }
    }
    shown
}

fn is_spelled(path: &Path) -> bool {
    let (Some(folder), Some(name)) = (path.parent(), path.file_name()) else { return false };
    let folder = if folder.as_os_str().is_empty() { Path::new(".") } else { folder };
    std::fs::read_dir(folder).is_ok_and(|mut all| all.any(|one| one.is_ok_and(|one| one.file_name() == name)))
}

fn read(shown: &Path, kept: &Kept) -> Option<(String, String)> {
    let path = shown.display().to_string();
    let text = match kept.get(&path) {
        Some(text) => text.clone(),
        None => std::fs::read_to_string(shown).ok()?,
    };
    Some((path, text))
}

pub(crate) fn joined((path, text): (&str, &str), kept: &Kept, kind: Kind) -> Files {
    let own = Path::new(path);
    let whole = std::path::absolute(own).unwrap_or_else(|_| own.to_path_buf());
    let above = whole.ancestors().skip(1);
    let packages: Vec<String> = above
        .take_while(|folder| folder.join("__init__.py").is_file())
        .map(|folder| folder.file_name().unwrap_or_default().to_string_lossy().into_owned())
        .collect();
    let stem = whole.file_stem().unwrap_or_default().to_string_lossy().into_owned();
    let root = up(own.parent().unwrap_or(own), packages.len());
    let name = packages.iter().rev().chain([&stem]).map(String::as_str).collect::<Vec<_>>().join(".");
    let find = |name: &str| {
        let place = root.join(name.replace('.', "/"));
        let package = place.join("__init__.py");
        let is_package = package.is_file();
        let shown = if is_package { package } else { place.with_extension("py") };
        let named = if is_package { place.as_path() } else { &shown };
        let (path, text) = read(&shown, kept).filter(|_| is_spelled(named))?;
        let whole = std::path::absolute(&shown).unwrap_or(shown).display().to_string();
        Some(Found { path, whole, text, is_package })
    };
    let text = kept.get(path).map_or(text, String::as_str).to_owned();
    let found = Found { path: path.to_owned(), whole: whole.display().to_string(), text, is_package: false };
    Files::joined((&name, found), &find, kind == Kind::Program)
}

fn import_line(edit: &Edit, sources: &Sources) -> Option<String> {
    let text = &edit.text;
    if text.ends_with('\n') && (text.starts_with("from ") || text.starts_with("import ")) {
        return Some(text.clone());
    }
    let name = text.strip_prefix(", ")?;
    let whole = Span { end: edit.span.start, ..sources.whole_lines(edit.span) };
    let (from, _) = sources.text(whole).split_once(" import ")?;
    from.starts_with("from ").then(|| format!("{from} import {name}\n"))
}

pub(crate) fn settled(errors: &mut [Diagnostic], sources: &Sources, files: &Files) {
    for error in errors.iter_mut() {
        let (path, _) = sources.place(error.span);
        for edit in error.fix.iter_mut().flat_map(|fix| &mut fix.edits) {
            if sources.place(edit.span).0 != path
                && let (Some(line), Some(top)) = (import_line(edit, sources), files.top(path))
            {
                *edit = Edit { span: Span { start: top, end: top, ..edit.span }, text: line };
            }
        }
        error.named_as_written();
    }
}
