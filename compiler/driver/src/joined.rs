use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write;

use crate::digests::{digest, digests};

pub(crate) struct Item<'a> {
    program: usize,
    pub(crate) between: Vec<&'a str>,
    pub(crate) names: Vec<&'a str>,
    pub(crate) at: Vec<usize>,
}

fn items(text: &str) -> Vec<&str> {
    let mut found = Vec::new();
    let mut rest = text;
    while !rest.is_empty() {
        let end = if rest.starts_with("define ") { "\n}\n" } else { "\n" };
        let long = rest.find(end).map_or(rest.len(), |at| at + end.len());
        let (item, after) = rest.split_at(long);
        found.push(item);
        rest = after;
    }
    found
}

fn name_at(text: &str) -> &str {
    let quoted = text.strip_prefix("@\"").and_then(|inside| inside.find('"'));
    let plain = |c: char| !(c.is_ascii_alphanumeric() || c == '_' || c == '.');
    let long = quoted.map_or_else(|| text[1..].find(plain).map_or(text.len(), |at| at + 1), |at| at + 3);
    &text[..long]
}

impl<'a> Item<'a> {
    fn read(program: usize, text: &'a str) -> Self {
        let mut item = Self { program, between: Vec::new(), names: Vec::new(), at: Vec::new() };
        let (mut from, mut at) = (0, 0);
        while let Some(next) = text[at..].find(['@', '%', '"']).map(|next| at + next) {
            let here = &text[next..];
            if let Some(quoted) = here.strip_prefix('"') {
                at = quoted.find('"').map_or(text.len(), |end| next + end + 2);
                continue;
            }
            let name = name_at(here);
            at = next + name.len();
            if here.starts_with('@') || here.starts_with("%C") {
                item.between.push(&text[from..next]);
                item.names.push(name);
                from = at;
            }
        }
        item.between.push(&text[from..]);
        item
    }

    fn has_address(&self) -> bool {
        self.between.get(1).is_some_and(|after| after.starts_with(" = internal"))
    }

    fn value(&self) -> Option<&str> {
        let name = self.names.first().filter(|_| self.has_address());
        name.copied().filter(|name| name.starts_with("@value.") || name.starts_with("@made."))
    }

    fn is_info(&self) -> bool {
        self.has_address() && self.names.first().is_some_and(|name| name.starts_with("@info."))
    }

    fn meaning(&self) -> u64 {
        if self.is_info() {
            return digest(self.names[0]);
        }
        let names = self.names.iter().zip(&self.at);
        let outside = names.map(|(name, at)| if *at == usize::MAX { *name } else { "" });
        digest((&self.between, outside.collect::<Vec<_>>(), self.value()))
    }

    fn is_own(&self) -> bool {
        let is_outside = self.between.get(1).is_some_and(|after| after.starts_with(" = external"));
        let is_definition = self.between[0].is_empty() || self.between[0].starts_with("define internal ");
        !self.names.is_empty() && !is_outside && is_definition
    }
}

pub(crate) fn read<'a>((program, text): (usize, &'a str), whole: &mut Vec<Item<'a>>) {
    let start = whole.len();
    whole.extend(items(text).into_iter().map(|item| Item::read(program, item)));
    let own = whole.iter().enumerate().skip(start).filter(|(_, item)| item.is_own());
    let known: BTreeMap<&str, usize> = own.map(|(at, item)| (item.names[0], at)).collect();
    for item in &mut whole[start..] {
        item.at = item.names.iter().map(|name| known.get(name).copied().unwrap_or(usize::MAX)).collect();
    }
}

fn meanings(whole: &[Item]) -> Vec<u64> {
    let links = whole.iter().map(|item| if item.is_info() { &[] } else { item.at.as_slice() });
    let links: Vec<&[usize]> = links.collect();
    let own: Vec<u64> = whole.iter().map(Item::meaning).collect();
    let same = digests(&links, &own);
    let mut before: BTreeMap<(usize, u64), usize> = BTreeMap::new();
    let apart = whole.iter().zip(&same).map(|(item, meaning)| {
        let count = before.entry((item.program, *meaning)).or_default();
        *count += usize::from(item.has_address());
        digest((*meaning, *count))
    });
    digests(&links, &apart.collect::<Vec<_>>())
}

impl Item<'_> {
    fn write(&self, meanings: &[u64], out: &mut String) {
        for (at, between) in self.between.iter().enumerate() {
            out.push_str(between);
            let Some(name) = self.names.get(at) else {
                continue;
            };
            let _ = match meanings.get(self.at[at]) {
                None => write!(out, "{name}"),
                Some(meaning) if name.starts_with('%') => write!(out, "%C{meaning:016x}"),
                Some(meaning) => write!(out, "@own{meaning:016x}"),
            };
        }
    }
}

#[derive(Default)]
struct Infos<'a> {
    found: BTreeMap<u64, BTreeMap<String, Vec<usize>>>,
    starts: BTreeMap<usize, String>,
    whole: String,
    meanings: &'a [u64],
}

impl Infos<'_> {
    fn add(&mut self, item: &Item, meaning: u64) {
        let mut text = String::new();
        item.write(self.meanings, &mut text);
        let (_, held) = text.split_once(" = internal constant ").unwrap_or_default();
        let programs = self.found.entry(meaning).or_default().entry(held.to_owned()).or_default();
        programs.push(item.program);
    }

    fn write(&mut self) {
        for (meaning, all) in std::mem::take(&mut self.found) {
            let name = format!("@own{meaning:016x}");
            if let Some(held) = all.keys().next().filter(|_| all.len() == 1) {
                let _ = write!(self.whole, "{name} = internal constant {held}");
                continue;
            }
            let count = |held: &str| held.split_once('}').map_or(0, |(kinds, _)| kinds.split(',').count());
            let most = all.keys().map(|held| count(held)).max().unwrap_or(0);
            let _ = writeln!(self.whole, "{name} = internal global [{most} x i64] zeroinitializer");
            for (held, programs) in all {
                let (from, kind) = (digest((meaning, &held)), format!("[{} x i64]", count(&held)));
                let _ = write!(self.whole, "@own{from:016x} = internal constant {held}");
                let copies = format!(
                    "  %own{from:016x} = load {kind}, ptr @own{from:016x}\n  store {kind} %own{from:016x}, ptr {name}\n"
                );
                programs.iter().for_each(|one| self.starts.entry(*one).or_default().push_str(&copies));
            }
        }
    }
}

pub(crate) fn joined(texts: &[String]) -> String {
    let mut whole = Vec::new();
    for (program, text) in texts.iter().enumerate() {
        read((program, text), &mut whole);
    }
    let meanings = meanings(&whole);
    let mut infos = Infos { meanings: &meanings, ..Infos::default() };
    for (item, meaning) in whole.iter().zip(&meanings).filter(|(item, _)| item.is_info()) {
        infos.add(item, *meaning);
    }
    infos.write();
    let (mut kinds, mut rest) = (String::new(), infos.whole);
    let mut written = BTreeSet::new();
    let others = whole.iter().zip(&meanings).filter(|(item, _)| !item.is_info());
    for (item, _) in others.filter(|(_, meaning)| written.insert(**meaning)) {
        let is_kind = item.names.first().is_some_and(|name| name.starts_with('%'));
        let mut text = String::new();
        item.write(&meanings, &mut text);
        if let Some(starts) = infos.starts.get(&item.program).filter(|_| text.starts_with("define i32 @main"))
        {
            text = text.replacen("{\n", &format!("{{\n{starts}"), 1);
        }
        if is_kind { &mut kinds } else { &mut rest }.push_str(&text);
    }
    kinds + &rest
}
