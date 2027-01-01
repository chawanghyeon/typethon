use std::collections::BTreeMap;
use std::fmt::Write;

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

    fn is_own(&self) -> bool {
        let start = self.between[0];
        let outside = self.names.first().is_none_or(|name| name.starts_with("@main_"));
        let external = self.between.get(1).is_some_and(|after| after.starts_with(" = external"));
        !outside && !external && (start.is_empty() || start.starts_with("define "))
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

fn numbered<K: Ord>(keys: impl Iterator<Item = K>) -> (Vec<usize>, usize) {
    let mut numbers = BTreeMap::new();
    let found = keys
        .map(|key| {
            let next = numbers.len();
            *numbers.entry(key).or_insert(next)
        })
        .collect();
    (found, numbers.len())
}

fn refined(whole: &[Item], (mut found, mut count): (Vec<usize>, usize)) -> (Vec<usize>, usize) {
    loop {
        let parts = |item: &Item| -> Vec<usize> {
            item.at.iter().map(|at| found.get(*at).copied().unwrap_or(usize::MAX)).collect()
        };
        let next = numbered(whole.iter().enumerate().map(|(at, item)| (found[at], parts(item))));
        if next.1 == count {
            return next;
        }
        (found, count) = next;
    }
}

fn meanings(whole: &[Item]) -> Vec<usize> {
    let outside = |item: &Item| -> Vec<String> {
        let names = item.names.iter().zip(&item.at);
        names.map(|(name, at)| if *at == usize::MAX { (*name).to_owned() } else { String::new() }).collect()
    };
    let same = refined(whole, numbered(whole.iter().map(|item| (&item.between, outside(item)))));
    let mut before: BTreeMap<(usize, usize), usize> = BTreeMap::new();
    let apart = whole.iter().zip(&same.0).map(|(item, meaning)| {
        let count = before.entry((item.program, *meaning)).or_default();
        *count += usize::from(item.has_address());
        (*meaning, *count)
    });
    refined(whole, numbered(apart)).0
}

impl Item<'_> {
    fn write(&self, meanings: &[usize], out: &mut String) {
        for (at, between) in self.between.iter().enumerate() {
            out.push_str(between);
            let Some(name) = self.names.get(at) else {
                continue;
            };
            let _ = match meanings.get(self.at[at]) {
                None => write!(out, "{name}"),
                Some(meaning) if name.starts_with('%') => write!(out, "%C{meaning}"),
                Some(meaning) => write!(out, "@own{meaning}"),
            };
        }
    }
}

pub(crate) fn joined(texts: &[String]) -> String {
    let mut whole = Vec::new();
    for (program, text) in texts.iter().enumerate() {
        read((program, text), &mut whole);
    }
    let meanings = meanings(&whole);
    let (mut kinds, mut rest) = (String::new(), String::new());
    let mut written = 0;
    for (item, meaning) in whole.iter().zip(&meanings) {
        if *meaning < written {
            continue;
        }
        written = meaning + 1;
        let is_kind = item.names.first().is_some_and(|name| name.starts_with('%'));
        item.write(&meanings, if is_kind { &mut kinds } else { &mut rest });
    }
    kinds + &rest
}
