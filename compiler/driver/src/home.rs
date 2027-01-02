use std::collections::BTreeSet;
use std::ffi::OsStr;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use store::{Store, key};

use diagnostics::{Diagnostic, Source, Sources};
use syntax::{Around, Files, Module, Name};

use crate::shelf::Shelf;

type Imported = Vec<(Name, Module)>;

pub struct Home {
    pub(crate) runtime: PathBuf,
    cache: PathBuf,
    pub(crate) library: Vec<Module>,
    pub(crate) sources: Vec<(String, String)>,
    pub(crate) shared: OnceLock<Result<PathBuf, String>>,
    pub(crate) shelf: Shelf,
    store: OnceLock<Option<Store>>,
    edition: OnceLock<String>,
    offers: OnceLock<Vec<(String, String)>>,
    folder: PathBuf,
}

fn is_other(path: &Path) -> bool {
    path.file_stem().is_some_and(|stem| stem.to_string_lossy().contains('.'))
}

impl Home {
    pub fn find() -> io::Result<Self> {
        let program = std::env::current_exe()?;
        let beside = program.parent().unwrap_or(Path::new("."));
        let installed = beside.join("../lib/typethon");
        let (library, runtime) = if installed.is_dir() {
            (installed.join("library"), installed.join("libsys.a"))
        } else {
            (Path::new(env!("CARGO_MANIFEST_DIR")).join("../../library"), beside.join("libsys.a"))
        };
        let home = std::env::var_os("HOME").map_or_else(std::env::temp_dir, PathBuf::from);
        let cache =
            std::env::var_os("TYPETHON_CACHE").map_or(home.join(".cache/typethon/rust"), PathBuf::from);
        let folder = library.clone();
        let mut found = Self {
            runtime,
            cache,
            library: Vec::new(),
            sources: Vec::new(),
            shared: OnceLock::new(),
            shelf: Shelf::default(),
            store: OnceLock::new(),
            edition: OnceLock::new(),
            offers: OnceLock::new(),
            folder,
        };
        let mut paths = Vec::new();
        for entry in fs::read_dir(library.join("builtins"))? {
            paths.push(entry?.path());
        }
        paths.sort();
        for path in paths {
            found.read(&path)?;
        }
        Ok(found)
    }

    pub(crate) fn store(&self) -> io::Result<&Store> {
        let store = self.store.get_or_init(|| Store::open(&self.cache).ok()).as_ref();
        store.ok_or_else(|| io::Error::other(format!("cannot write to {}", self.cache.display())))
    }

    pub(crate) fn edition(&self) -> &str {
        self.edition.get_or_init(|| {
            let about = std::env::current_exe().and_then(fs::metadata);
            let compiler = about.and_then(|about| Ok(format!("{} {:?}", about.len(), about.modified()?)));
            let texts = self.sources.iter().flat_map(|(path, text)| [path.as_str(), text.as_str()]);
            let parts: Vec<&str> = compiler.as_deref().into_iter().chain(texts).collect();
            key(&parts)
        })
    }

    fn read(&mut self, path: &Path) -> io::Result<()> {
        let text = fs::read_to_string(path)?;
        let file = diagnostics::small(self.library.len() + 1);
        let module = syntax::read(file, &text)
            .map_err(|e| io::Error::other(format!("{}: {}", path.display(), e.message)))?;
        self.library.push(module);
        self.sources.push((path.display().to_string(), text));
        Ok(())
    }

    pub(crate) fn text_of(&self, name: &str, is_program: bool) -> Option<(PathBuf, String)> {
        let path = self.folder.join(name.replace('.', "/")).with_extension("py");
        if !path.parent().is_some_and(Path::is_dir) {
            return None;
        }
        let other = path.with_extension("module.py");
        let path = if !is_program && other.is_file() { other } else { path };
        fs::read_to_string(&path).ok().map(|text| (path, text))
    }

    pub(crate) fn imported(
        &self,
        program: &Module,
        sources: &mut Sources,
        around: &Around,
    ) -> Result<Imported, Vec<Diagnostic>> {
        let mut found: Imported = Vec::new();
        let mut seen = BTreeSet::from([Name::from("builtins")]);
        let first = |module: &Module| module.imports().into_iter().rev().map(|name| (name, None));
        let mut waiting: Vec<(Name, Option<Module>)> = first(program).collect();
        while let Some((name, read)) = waiting.pop() {
            if let Some(module) = read {
                found.push((name, module));
                continue;
            }
            let Some((path, text)) =
                seen.insert(name.clone()).then(|| self.text_of(&name, around.is_program)).flatten()
            else {
                continue;
            };
            let file = diagnostics::small(sources.0.len());
            sources.0.push(Source { path: path.display().to_string(), text, parts: Vec::new() });
            let text = sources.0.last().map_or("", |source| source.text.as_str());
            let module = syntax::read_around(file, text, around)?;
            let inner: Vec<_> = first(&module).collect();
            waiting.push((name, Some(module)));
            waiting.extend(inner);
        }
        Ok(found)
    }

    fn offered(&self) -> io::Result<Vec<(String, PathBuf)>> {
        let mut found = Vec::new();
        let mut folders = vec![(String::new(), self.folder.clone())];
        while let Some((front, folder)) = folders.pop() {
            for entry in fs::read_dir(folder)? {
                let path = entry?.path();
                let Some(stem) = path.file_stem().and_then(OsStr::to_str) else { continue };
                let name = format!("{front}{stem}");
                if path.is_dir() {
                    folders.extend((name != "builtins").then(|| (format!("{name}."), path)));
                } else if !is_other(&path) {
                    found.push((name, path));
                }
            }
        }
        found.sort();
        Ok(found)
    }

    fn offers(&self) -> Vec<(String, String)> {
        let listed = |(name, path): (String, PathBuf)| {
            let text = fs::read_to_string(path).unwrap_or_default();
            let listed = text.split_once("__all__ = [").and_then(|(_, rest)| rest.split_once(']'));
            (name, listed.map_or_else(String::new, |(names, _)| names.to_owned()))
        };
        self.offered().unwrap_or_default().into_iter().map(listed).collect()
    }

    pub(crate) fn home_of(&self, name: &str) -> Option<Name> {
        let offers = self.offers.get_or_init(|| self.offers());
        if offers.iter().any(|(known, _)| known == name) {
            return Some(name.into());
        }
        let quoted = format!("\"{name}\"");
        offers.iter().find(|(_, names)| names.contains(&quoted)).map(|(known, _)| known.as_str().into())
    }

    pub(crate) fn sources(&self, files: &Files) -> Sources {
        let own = (files.path().to_owned(), files.text.clone());
        let made = |(path, text)| Source { path, text, parts: Vec::new() };
        let mut all: Vec<Source> =
            std::iter::once(own).chain(self.sources.iter().cloned()).map(made).collect();
        all[0].parts.clone_from(&files.parts);
        Sources(all)
    }
}
