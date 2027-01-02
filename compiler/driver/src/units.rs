use std::collections::{BTreeMap, BTreeSet};

use crate::joined::{Item, read};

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

fn role_of_function(item: &Item, small: usize) -> Role {
    let is_cold = item.between.iter().any(|text| text.contains(") cold noinline {\n"));
    let size: usize = item.between.iter().chain(&item.names).map(|text| text.len()).sum();
    if size < small && !is_cold { Role::Small } else { Role::Large }
}

fn role(item: &Item, small: usize) -> Role {
    let (start, after) = (item.between[0], item.between.get(1).copied().unwrap_or_default());
    let Some(name) = item.names.first() else {
        return Role::Outside;
    };
    if name.starts_with('%') {
        return Role::Kind;
    }
    if start.starts_with("define internal ") {
        return role_of_function(item, small);
    }
    match start {
        "" if after.starts_with(" = internal") || name.starts_with("@\"place.") => Role::Data,
        "" if after.starts_with(" = private") => Role::Text,
        _ if start.starts_with("define ") => Role::Entry,
        _ => Role::Outside,
    }
}

fn kind_of(text: &str) -> &str {
    let mut depth = 0;
    let end = text.find(|c: char| {
        depth += i32::from(matches!(c, '{' | '[')) - i32::from(matches!(c, '}' | ']'));
        depth == 0 && c == ' '
    });
    &text[..end.unwrap_or(text.len())]
}

pub(crate) struct Whole<'a> {
    items: Vec<Item<'a>>,
    roles: Vec<Role>,
    declared: BTreeMap<&'a str, usize>,
}

struct Part<'w> {
    how: &'static str,
    whole: &'w Whole<'w>,
    kinds: String,
    out: String,
    names: BTreeMap<usize, String>,
    waiting: Vec<usize>,
    outside: BTreeSet<&'w str>,
    is_data: bool,
}

impl<'w> Part<'w> {
    fn new(whole: &'w Whole<'w>, how: &'static str, is_data: bool) -> Self {
        let (names, outside) = (BTreeMap::new(), BTreeSet::new());
        let (kinds, out) = (String::new(), String::new());
        Self { how, whole, kinds, out, names, waiting: Vec::new(), outside, is_data }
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
        let rest = rest.replacen("private unnamed_addr ", "hidden ", 1).replacen("internal ", self.how, 1);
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

impl<'a> Whole<'a> {
    pub(crate) fn read(text: &'a str, small: usize) -> Self {
        let mut items = Vec::new();
        read((0, text), &mut items);
        let roles: Vec<Role> = items.iter().map(|item| role(item, small)).collect();
        let outside = items.iter().enumerate();
        let outside = outside.filter(|(at, item)| roles[*at] == Role::Outside && !item.names.is_empty());
        let declared = outside.map(|(at, item)| (item.names[0], at)).collect();
        Self { items, roles, declared }
    }

    pub(crate) fn data(&self) -> (String, Vec<usize>) {
        let mut data = Part::new(self, "hidden ", true);
        for (at, role) in self.roles.iter().enumerate() {
            if matches!(role, Role::Data | Role::Entry) {
                data.defined(at);
            }
        }
        data.filled();
        let is_apart = |at: &usize| {
            self.roles[*at] == Role::Large || (self.roles[*at] == Role::Small && data.names.contains_key(at))
        };
        let apart = (0..self.items.len()).filter(is_apart).collect();
        (data.whole(), apart)
    }

    pub(crate) fn name(&self, at: usize) -> &'a str {
        self.items[at].names[0]
    }

    pub(crate) fn split(&self, of: &[usize], (least, most): (usize, usize)) -> Vec<Vec<usize>> {
        let long = |at: &usize| self.items[*at].between.iter().map(|text| text.len()).sum::<usize>();
        let whole: usize = of.iter().map(long).sum();
        let each = (whole / most).max(least);
        let mut found: Vec<Vec<usize>> = Vec::new();
        let mut size = each;
        for at in of {
            if size >= each {
                found.push(Vec::new());
                size = 0;
            }
            size += long(at);
            found.last_mut().into_iter().for_each(|part| part.push(*at));
        }
        found
    }

    pub(crate) fn part(&self, of: &[usize]) -> String {
        let mut part = Part::new(self, "weak_odr hidden ", false);
        of.iter().for_each(|at| part.defined(*at));
        part.whole()
    }
}
