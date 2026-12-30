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
    let mut names = files(&root.join("tests"), "py")?;
    names.retain(|path| !path.starts_with(root.join("tests/limits")));
    let stems = names.iter().filter_map(|p| p.file_stem()?.to_str());
    Ok(stems.filter(|name| name.contains('_') && !name.starts_with("__")).map(str::to_owned).collect())
}

fn in_source(source: &Source, libraries: &BTreeSet<String>, tests: &BTreeSet<String>) -> Vec<Problem> {
    let mut found = Vec::new();
    for token in source.tokens.literals() {
        let Some(text) = text_of(&token.text) else {
            continue;
        };
        let parts = || text.split(['.', '/']);
        if let Some(name) = parts().find(|part| libraries.contains(*part)) {
            let shown = format!("the compiler names the library `{name}`");
            found.push(Problem::new(&source.path, token.line, "library-name", shown));
        }
        let test = parts().find(|part| tests.contains(*part));
        if let Some(name) = test.or_else(|| text.starts_with("tests/").then_some("tests")) {
            let shown = format!("the compiler names the test `{name}`");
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
