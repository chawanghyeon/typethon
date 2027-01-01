use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write;
use std::hash::{DefaultHasher, Hash, Hasher};

use mir::types::syntax::Literal;
use mir::types::{Classes, Type};

use crate::tables::Tables;

pub(crate) const TEXT: &str = "{ ptr, i64 }";
pub(crate) const PAIR: &str = "{ ptr, ptr }";
const NUMBERS: u64 = 4000;

pub(crate) struct Kinds<'a> {
    pub(crate) classes: &'a Classes,
    pub(crate) tables: Tables,
    numbers: BTreeMap<Type, usize>,
    taken: BTreeSet<usize>,
}

impl<'a> Kinds<'a> {
    pub(crate) fn new(classes: &'a Classes) -> Self {
        let first = [Type::None, Type::Int, Type::Float, Type::Bool, Type::Str];
        let numbers: BTreeMap<Type, usize> = first.into_iter().enumerate().map(|(at, of)| (of, at)).collect();
        let taken = numbers.values().copied().collect();
        Self { classes, tables: Tables::new(classes), numbers, taken }
    }

    pub(crate) fn number(&mut self, of: &Type) -> usize {
        if let Some(known) = self.numbers.get(of) {
            return *known;
        }
        let mut hasher = DefaultHasher::new();
        of.to_string().hash(&mut hasher);
        let start = usize::try_from(hasher.finish() % NUMBERS).unwrap_or(0);
        let is_free = |number: &usize| !self.taken.contains(number);
        let number = (start..).find(is_free).unwrap_or(start);
        self.taken.insert(number);
        self.numbers.insert(of.clone(), number);
        number
    }

    fn size(&self, of: &Type) -> (usize, usize) {
        match of {
            Type::Bool | Type::None | Type::Never | Type::Unknown => (1, 1),
            Type::Int | Type::Float | Type::Raw(_) | Type::To(_) => (8, 8),
            Type::Str | Type::Func(_) => (16, 8),
            Type::Lent(of) => self.size(of),
            Type::Part(part) => self.size(&part.of),
            Type::Tuple(all) => self.sizes(all.iter()),
            Type::Union(_) => (8 + 8 * self.words(of), 8),
            Type::Class(id, _) if self.classes[*id].is_open => (16, 8),
            Type::Class(id, _) | Type::Bare(id, _) => {
                self.sizes(self.classes[*id].fields.iter().map(|field| &field.kind))
            }
        }
    }

    fn sizes<'t>(&self, all: impl Iterator<Item = &'t Type>) -> (usize, usize) {
        let (mut size, mut most) = (0_usize, 1);
        for of in all {
            let (own, align) = self.size(of);
            size = size.next_multiple_of(align) + own;
            most = most.max(align);
        }
        (size.next_multiple_of(most), most)
    }

    pub(crate) fn words(&self, union: &Type) -> usize {
        let sizes = union.members().iter().map(|one| {
            let size = if self.classes.is_boxed(one) { 8 } else { self.size(one).0 };
            size.div_ceil(8)
        });
        sizes.max().unwrap_or(0)
    }

    pub(crate) fn held(&self, of: &Type) -> String {
        let plain = match of {
            Type::Int => "i64",
            Type::Float => "double",
            Type::Str => TEXT,
            Type::Raw(_) | Type::To(_) => "ptr",
            Type::Func(_) => PAIR,
            Type::Bool | Type::None | Type::Never | Type::Unknown => "i1",
            _ => return self.held_parts(of),
        };
        plain.to_owned()
    }

    fn held_parts(&self, of: &Type) -> String {
        match of {
            Type::Lent(of) => self.held(of),
            Type::Class(id, _) if self.classes[*id].is_open => PAIR.to_owned(),
            Type::Class(id, _) | Type::Bare(id, _) => format!("%C{}", id.0),
            Type::Tuple(all) => {
                let parts: Vec<String> = all.iter().map(|one| self.held(one)).collect();
                format!("{{ {} }}", parts.join(", "))
            }
            _ => format!("{{ i64, [{} x i64] }}", self.words(of)),
        }
    }

    pub(crate) fn bytes(&self, of: &Type) -> String {
        format!("ptrtoint (ptr getelementptr ({}, ptr null, i64 1) to i64)", self.held(of))
    }

    pub(crate) fn answer(&self, of: &Type, lends: bool) -> String {
        match of {
            Type::None | Type::Never => "i1".to_owned(),
            _ if lends => "{ i1, ptr }".to_owned(),
            _ if of.is_register() => format!("{{ i1, {} }}", self.held(of)),
            _ => "i1".to_owned(),
        }
    }

    pub(crate) fn through_out(of: &Type, lends: bool) -> bool {
        !lends && !of.is_register()
    }

    pub(crate) fn declared(&self) -> String {
        let mut out = String::new();
        for (at, class) in self.classes.0.iter().enumerate() {
            let fields: Vec<String> = class.fields.iter().map(|field| self.held(&field.kind)).collect();
            let _ = writeln!(out, "%C{at} = type {{ {} }}", fields.join(", "));
        }
        out
    }
}

pub(crate) fn text(value: &[u8]) -> String {
    let mut out = String::from("c\"");
    for byte in value {
        if (0x20..0x7f).contains(byte) && *byte != b'"' && *byte != b'\\' {
            out.push(char::from(*byte));
        } else {
            let _ = write!(out, "\\{byte:02X}");
        }
    }
    out.push('"');
    out
}

pub(crate) fn literal_kind(value: &Literal) -> Type {
    match value {
        Literal::None => Type::None,
        Literal::Bool(_) => Type::Bool,
        Literal::Int(_) | Literal::HugeInt => Type::Int,
        Literal::Float(_) => Type::Float,
        Literal::Str(_) | Literal::Bytes(_) => Type::Str,
    }
}

pub(crate) struct Texts {
    known: BTreeMap<(Vec<u8>, usize), usize>,
    pub(crate) out: String,
}

impl Texts {
    pub(crate) fn new() -> Self {
        Self { known: BTreeMap::new(), out: String::new() }
    }

    fn number(&mut self, value: &str) -> usize {
        self.held(value.as_bytes(), value.chars().count())
    }

    fn held(&mut self, value: &[u8], letters: usize) -> usize {
        let key = (value.to_vec(), letters);
        if let Some(at) = self.known.get(&key) {
            return *at;
        }
        let at = self.known.len();
        self.known.insert(key, at);
        let _ = writeln!(
            self.out,
            "@text{at} = private unnamed_addr constant {{ i64, i64, [{} x i8] }} {{ i64 -1, i64 {}, [{} x i8] {} }}, align 8",
            value.len(),
            letters,
            value.len(),
            text(value)
        );
        at
    }

    pub(crate) fn block(&mut self, value: &str) -> String {
        format!("@text{}", self.number(value))
    }

    pub(crate) fn name(&mut self, value: &str) -> String {
        format!("getelementptr (i8, ptr @text{}, i64 16)", self.number(value))
    }

    pub(crate) fn literal(&mut self, value: &Literal) -> String {
        match value {
            Literal::None | Literal::HugeInt => "false".to_owned(),
            Literal::Bytes(b) => format!("{{ ptr @text{}, i64 {} }}", self.held(b, b.len()), b.len()),
            Literal::Bool(b) => b.to_string(),
            Literal::Int(n) => n.to_string(),
            Literal::Float(x) => format!("0x{:016X}", x.to_bits()),
            Literal::Str(s) => format!("{{ ptr @text{}, i64 {} }}", self.number(s), s.len()),
        }
    }
}
