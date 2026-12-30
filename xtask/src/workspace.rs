use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use syn::File;

use crate::tokens::{Tokens, tokens};

pub(crate) struct Source {
    pub(crate) path: String,
    pub(crate) text: String,
    pub(crate) tree: File,
    pub(crate) tokens: Tokens,
}

impl Source {
    pub(crate) fn owner(&self) -> &str {
        let deep = usize::from(self.is_in("compiler")) + 1;
        let end = self.path.match_indices('/').nth(deep - 1).map_or(self.path.len(), |(at, _)| at);
        self.path.get(..end).unwrap_or(&self.path)
    }

    pub(crate) fn is_in(&self, folder: &str) -> bool {
        self.path.strip_prefix(folder).is_some_and(|rest| rest.starts_with('/'))
    }
}

pub(crate) struct Workspace {
    pub(crate) root: PathBuf,
    pub(crate) sources: Vec<Source>,
    pub(crate) problems: Vec<Problem>,
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) struct Problem {
    pub(crate) path: String,
    pub(crate) line: usize,
    pub(crate) rule: &'static str,
    pub(crate) text: String,
}

impl Problem {
    pub(crate) fn new(path: &str, line: usize, rule: &'static str, text: String) -> Self {
        Self { path: path.to_owned(), line, rule, text }
    }

    pub(crate) fn shown(&self) -> String {
        format!("{}:{}: {}: {}", self.path, self.line, self.rule, self.text)
    }
}

impl Workspace {
    pub(crate) fn read(root: &Path) -> io::Result<Self> {
        let mut found = Self { root: root.to_owned(), sources: Vec::new(), problems: Vec::new() };
        for folder in ["compiler", "sys", "xtask"] {
            for path in files(&root.join(folder), "rs")? {
                found.add(&path)?;
            }
        }
        Ok(found)
    }

    fn add(&mut self, path: &Path) -> io::Result<()> {
        let text = fs::read_to_string(path)?;
        let path = relative(&self.root, path);
        match (syn::parse_file(&text), tokens(&text)) {
            (Ok(tree), Ok(tokens)) => self.sources.push(Source { path, text, tree, tokens }),
            (Err(error), _) | (_, Err(error)) => {
                let line = error.span().start().line;
                self.problems.push(Problem::new(&path, line, "syntax", error.to_string()));
            }
        }
        Ok(())
    }
}

pub(crate) fn relative(root: &Path, path: &Path) -> String {
    path.strip_prefix(root).unwrap_or(path).to_string_lossy().into_owned()
}

pub(crate) fn entries(folder: &Path) -> io::Result<Vec<PathBuf>> {
    if !folder.is_dir() {
        return Ok(Vec::new());
    }
    let mut found =
        fs::read_dir(folder)?.map(|entry| entry.map(|e| e.path())).collect::<io::Result<Vec<_>>>()?;
    found.sort();
    Ok(found)
}

pub(crate) fn files(folder: &Path, suffix: &str) -> io::Result<Vec<PathBuf>> {
    let mut found = Vec::new();
    for path in entries(folder)? {
        if path.is_dir() {
            found.extend(files(&path, suffix)?);
        } else if path.extension().is_some_and(|e| e == suffix) {
            found.push(path);
        }
    }
    Ok(found)
}
