use std::collections::BTreeMap;
use std::io;
use std::path::PathBuf;
use std::sync::{Mutex, PoisonError};

use store::{Store, key};

type Known = BTreeMap<String, String>;

#[derive(Default)]
pub(crate) struct Shelf {
    known: Mutex<BTreeMap<String, Known>>,
}

fn read(store: &Store, about: &str) -> Known {
    let text = store.told(&key(&["shelf", about])).unwrap_or_default();
    let mut found = Known::new();
    for line in text.lines() {
        let (object, names) = line.split_once(' ').unwrap_or_default();
        if store.find(object).is_some() {
            found.extend(names.split(' ').map(|name| (name.to_owned(), object.to_owned())));
        }
    }
    found
}

fn written(known: &Known) -> String {
    let mut lines: BTreeMap<&str, String> = BTreeMap::new();
    for (name, object) in known {
        let line = lines.entry(object).or_insert_with(|| object.clone());
        line.push(' ');
        line.push_str(name);
    }
    lines.into_values().map(|line| line + "\n").collect()
}

impl Shelf {
    fn on<T>(&self, store: &Store, about: &str, each: impl FnOnce(&mut Known) -> T) -> T {
        let mut all = self.known.lock().unwrap_or_else(PoisonError::into_inner);
        each(all.entry(about.to_owned()).or_insert_with(|| read(store, about)))
    }

    pub(crate) fn find(&self, store: &Store, about: &str, names: &[&str]) -> Vec<Option<PathBuf>> {
        self.on(store, about, |known| {
            names.iter().map(|name| known.get(*name).map(|object| store.place(object))).collect()
        })
    }

    pub(crate) fn put(&self, store: &Store, about: &str, names: &[&str], object: &str) -> io::Result<()> {
        self.on(store, about, |known| {
            known.extend(names.iter().map(|name| ((*name).to_owned(), object.to_owned())));
            store.tell(&key(&["shelf", about]), &written(known))
        })
    }
}
