use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use diagnostics::{Source, Sources};
use syntax::Module;

pub struct Home {
    pub(crate) runtime: PathBuf,
    pub(crate) cache: PathBuf,
    pub(crate) library: Vec<Module>,
    pub(crate) sources: Vec<(String, String)>,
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
        let mut found = Self { runtime, cache, library: Vec::new(), sources: Vec::new() };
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

    fn read(&mut self, path: &Path) -> io::Result<()> {
        let text = fs::read_to_string(path)?;
        let file = diagnostics::small(self.library.len() + 1);
        let module = syntax::read(file, &text)
            .map_err(|e| io::Error::other(format!("{}: {}", path.display(), e.message)))?;
        self.library.push(module);
        self.sources.push((path.display().to_string(), text));
        Ok(())
    }

    pub(crate) fn sources(&self, path: &str, text: &str) -> Sources {
        let own = Source { path: path.to_owned(), text: text.to_owned() };
        let library =
            self.sources.iter().map(|(path, text)| Source { path: path.clone(), text: text.clone() });
        Sources(std::iter::once(own).chain(library).collect())
    }
}
