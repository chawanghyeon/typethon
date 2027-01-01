use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet};
use std::hash::{DefaultHasher, Hash, Hasher};

use crate::joined::{Item, read};

const LEAST: usize = 700_000;
const LIBRARY: usize = 250_000;
const PROGRAM: usize = 50_000;
const SMALL: usize = 9000;

#[derive(Clone, Copy, PartialEq)]
enum Role {
    Kind,
    Text,
    Data,
    Small,
    Large,
    Entry,
    Outside,
}

fn role_of_function(item: &Item) -> Role {
    let is_cold = item.between.iter().any(|text| text.contains(") cold noinline {\n"));
    let size: usize = item.between.iter().chain(&item.names).map(|text| text.len()).sum();
    if size < SMALL && !is_cold { Role::Small } else { Role::Large }
}

fn role(item: &Item) -> Role {
    let (start, after) = (item.between[0], item.between.get(1).copied().unwrap_or_default());
    let Some(name) = item.names.first() else {
        return Role::Outside;
    };
    if name.starts_with('%') {
        return Role::Kind;
    }
    if start.starts_with("define internal ") {
        return role_of_function(item);
    }
    match start {
        "" if after.starts_with(" = internal") || name.starts_with("@\"place.") => Role::Data,
        "" if after.starts_with(" = private") => Role::Text,
        _ if start.starts_with("define ") => Role::Entry,
        _ => Role::Outside,
    }
}

fn hashed(name: &str) -> usize {
    let mut hasher = DefaultHasher::new();
    name.hash(&mut hasher);
    usize::try_from(hasher.finish() >> 32).unwrap_or(0)
}

fn kind_of(text: &str) -> &str {
    let mut depth = 0;
    let end = text.find(|c: char| {
        depth += i32::from(matches!(c, '{' | '[')) - i32::from(matches!(c, '}' | ']'));
        depth == 0 && c == ' '
    });
    &text[..end.unwrap_or(text.len())]
}

struct Whole<'a> {
    items: Vec<Item<'a>>,
    roles: Vec<Role>,
    declared: BTreeMap<&'a str, usize>,
}

struct Part<'w> {
    whole: &'w Whole<'w>,
    kinds: String,
    out: String,
    names: BTreeMap<usize, String>,
    waiting: Vec<usize>,
    outside: BTreeSet<&'w str>,
    is_data: bool,
}

impl<'w> Part<'w> {
    fn new(whole: &'w Whole<'w>, is_data: bool) -> Self {
        let (names, outside) = (BTreeMap::new(), BTreeSet::new());
        Self { whole, kinds: String::new(), out: String::new(), names, waiting: Vec::new(), outside, is_data }
    }

    fn named(&mut self, at: usize) -> String {
        if let Some(name) = self.names.get(&at) {
            return name.clone();
        }
        let number = self.names.len();
        let name = match self.whole.roles[at] {
            Role::Kind => format!("%C{number}"),
            Role::Text => format!("@text{number}"),
            _ => self.whole.items[at].names[0].to_owned(),
        };
        self.names.insert(at, name.clone());
        self.waiting.push(at);
        name
    }

    fn written(&mut self, at: usize, is_short: bool) -> String {
        let item = &self.whole.items[at];
        let mut out = String::new();
        for (part, between) in item.between.iter().enumerate() {
            out.push_str(between);
            if is_short && between.contains('\n') {
                break;
            }
            let Some(name) = item.names.get(part) else {
                continue;
            };
            if self.whole.roles.get(item.at[part]).is_some() {
                out.push_str(&self.named(item.at[part]));
            } else {
                self.outside.insert(name);
                out.push_str(name);
            }
        }
        out
    }

    fn defined(&mut self, at: usize) {
        self.named(at);
        self.waiting.retain(|one| *one != at);
        let text = self.written(at, false);
        let (start, rest) = text.split_once(" = ").filter(|_| text.starts_with('@')).unwrap_or(("", &text));
        let rest = rest.replacen("private unnamed_addr ", "hidden ", 1).replacen("internal ", "hidden ", 1);
        self.out.push_str(start);
        self.out.push_str(if start.is_empty() { "" } else { " = " });
        self.out.push_str(&rest);
    }

    fn declared(&mut self, at: usize) {
        if self.whole.roles[at] != Role::Data {
            let text = self.written(at, true);
            let head = text.split(" {\n").next().unwrap_or_default();
            let head =
                head.trim_end_matches(" presplitcoroutine").replacen("define internal", "declare hidden", 1);
            self.out.push_str(&head);
            return self.out.push('\n');
        }
        let text = self.written(at, false);
        let (name, rest) = text.split_once(" = ").unwrap_or_default();
        let (how, rest) =
            rest.split_once("constant ").map_or(("global", rest), |(_, rest)| ("constant", rest));
        let rest = rest.strip_prefix("internal global ").unwrap_or(rest);
        self.out.push_str(&format!("{name} = external hidden {how} {}\n", kind_of(rest)));
    }

    fn filled(&mut self) {
        while let Some(at) = self.waiting.pop() {
            match self.whole.roles[at] {
                Role::Small if !self.is_data => {
                    let text = self.written(at, false);
                    self.out.push_str(&text);
                }
                Role::Text => {
                    let text = self.written(at, false);
                    self.out.push_str(&text);
                }
                Role::Kind => {
                    let text = self.written(at, false);
                    self.kinds.push_str(&text);
                }
                _ => self.declared(at),
            }
        }
    }

    fn whole(mut self) -> String {
        self.filled();
        for name in &self.outside {
            if let Some(at) = self.whole.declared.get(name) {
                let item = &self.whole.items[*at];
                let parts = item.between.iter().zip(item.names.iter().chain([&""]));
                parts.for_each(|(between, name)| self.out.extend([*between, *name]));
            }
        }
        for item in self.whole.items.iter().filter(|item| item.names.is_empty()) {
            self.out.push_str(item.between[0]);
        }
        self.kinds + &self.out
    }
}

fn homes(whole: &Whole, needed: &BTreeSet<usize>) -> Vec<Vec<usize>> {
    let mut groups = [(0, Vec::new()), (0, Vec::new())];
    for (at, item) in whole.items.iter().enumerate() {
        if whole.roles[at] == Role::Large || needed.contains(&at) {
            let of_program = item.names.iter().any(|name| name.starts_with("@\"place."));
            let (size, all) = &mut groups[usize::from(of_program)];
            *size += item.between.iter().map(|text| text.len()).sum::<usize>();
            all.push(at);
        }
    }
    let mut found = Vec::new();
    for ((size, all), long) in groups.into_iter().zip([LIBRARY, PROGRAM]) {
        let count = (size / long + 1).next_power_of_two();
        let mut units = vec![Vec::new(); count];
        for at in all {
            units[hashed(whole.items[at].names[0]) % count].push(at);
        }
        found.extend(units.into_iter().filter(|unit| !unit.is_empty()));
    }
    found
}

pub(crate) fn units(text: String) -> Vec<String> {
    if text.len() < LEAST {
        return vec![text];
    }
    let mut items = Vec::new();
    read((0, &text), &mut items);
    let roles: Vec<Role> = items.iter().map(role).collect();
    let outside =
        items.iter().enumerate().filter(|(at, item)| roles[*at] == Role::Outside && !item.names.is_empty());
    let declared = outside.map(|(at, item)| (item.names[0], at)).collect();
    let whole = Whole { items, roles, declared };
    let mut data = Part::new(&whole, true);
    for (at, role) in whole.roles.iter().enumerate() {
        if matches!(role, Role::Data | Role::Entry) {
            data.defined(at);
        }
    }
    data.filled();
    let needed = data.names.keys().filter(|at| whole.roles[**at] == Role::Small).copied().collect();
    let mut found = vec![data.whole()];
    for home in homes(&whole, &needed) {
        let mut part = Part::new(&whole, false);
        home.into_iter().for_each(|at| part.defined(at));
        found.push(part.whole());
    }
    found.sort_by_key(|unit| Reverse(unit.len()));
    found
}
