use std::collections::BTreeSet;
use std::io;
use std::path::Path;

use crate::workspace::{Problem, Source, Workspace, entries, files};

const LANGUAGE: &str = "builtins";

pub(crate) fn problems(space: &Workspace) -> io::Result<Vec<Problem>> {
    let libraries = libraries(&space.root)?;
    let tests = tests(&space.root)?;
    let mut found = Vec::new();
    for source in space.sources.iter().filter(|s| s.is_in("compiler")) {
        found.extend(in_source(source, &libraries, &tests));
    }
    Ok(found)
}

fn libraries(root: &Path) -> io::Result<BTreeSet<String>> {
    let names = entries(&root.join("library"))?;
    let stems = names.iter().filter_map(|p| p.file_stem()?.to_str());
    Ok(stems.filter(|name| *name != LANGUAGE && !name.starts_with('.')).map(str::to_owned).collect())
}

fn tests(root: &Path) -> io::Result<BTreeSet<String>> {
    let names = files(&root.join("tests"), "py")?;
    let stems = names.iter().filter_map(|p| p.file_stem()?.to_str());
    Ok(stems.filter(|name| name.contains('_') && !name.starts_with("__")).map(str::to_owned).collect())
}

fn in_source(source: &Source, libraries: &BTreeSet<String>, tests: &BTreeSet<String>) -> Vec<Problem> {
    let mut found = Vec::new();
    for token in source.tokens.literals() {
        let Some(text) = text_of(&token.text) else {
            continue;
        };
        let head = text.split(['.', '/']).next().unwrap_or(text);
        if libraries.contains(head) {
            let shown = format!("the compiler names the library `{head}`");
            found.push(Problem::new(&source.path, token.line, "library-name", shown));
        }
        if tests.contains(head) || text.starts_with("tests/") {
            let shown = format!("the compiler names the test `{head}`");
            found.push(Problem::new(&source.path, token.line, "test-name", shown));
        }
    }
    found
}

fn text_of(literal: &str) -> Option<&str> {
    let start = literal.find('"')?;
    let end = literal.rfind('"')?;
    literal.get(start + 1..end)
}
