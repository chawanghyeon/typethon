use std::collections::BTreeSet;
use std::io;
use std::path::{Path, PathBuf};

use store::{Store, key};

use crate::Home;
use crate::make::{Effort, compiler, edition, objects};
use crate::units::Whole;

const LEAST: usize = 250_000;

pub(crate) struct How {
    pub(crate) effort: Effort,
    pub(crate) copied: usize,
    pub(crate) parts: usize,
}

fn named(object: &Path) -> String {
    object.file_name().map_or_else(String::new, |name| name.to_string_lossy().into_owned())
}

pub(crate) fn gathered((home, store): (&Home, &Store), text: &str, how: &How) -> io::Result<Vec<PathBuf>> {
    let about = key(&[&edition(&compiler()), how.effort.option(), &how.copied.to_string()]);
    let whole = Whole::read(text, how.copied);
    let (data, apart) = whole.data();
    let names: Vec<&str> = apart.iter().map(|at| whole.name(*at)).collect();
    let known = home.shelf.find(store, &about, &names);
    let wanted = apart.iter().zip(&known).filter(|(_, known)| known.is_none());
    let wanted: Vec<usize> = wanted.map(|(at, _)| *at).collect();
    let parts = whole.split(&wanted, (LEAST, how.parts));
    let codes: Vec<String> = parts.iter().map(|part| whole.part(part)).chain([data]).collect();
    let made = objects(store, &codes, (how.effort, how.parts))?;
    for (part, object) in parts.iter().zip(&made) {
        let names: Vec<&str> = part.iter().map(|at| whole.name(*at)).collect();
        home.shelf.put(store, &about, &names, &named(object))?;
    }
    let all: BTreeSet<PathBuf> = known.into_iter().flatten().chain(made).collect();
    Ok(all.into_iter().collect())
}
