use std::collections::BTreeSet;
use std::fmt::{self, Display};
use std::sync::Arc;

use syntax::diagnostics::Span;
use syntax::{Literal, Name, Passing};

use crate::Part;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct ClassId(pub u32);

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Mode {
    Read,
    Change,
    Keep,
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct FuncType {
    pub params: Vec<(Mode, Type)>,
    pub result: Type,
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Type {
    Int,
    Float,
    Bool,
    Str,
    None,
    Never,
    Unknown,
    Class(ClassId, Name),
    Bare(ClassId, Name),
    Tuple(Arc<[Type]>),
    Union(Arc<[Type]>),
    Raw(Arc<Type>),
    Func(Arc<FuncType>),
    Lent(Arc<Type>),
    To(Arc<Type>),
    Part(Arc<Part>),
}

impl Type {
    pub fn is_number(&self) -> bool {
        matches!(self, Self::Int | Self::Float)
    }

    pub fn lent(&self) -> Option<&Self> {
        match self {
            Self::Lent(of) | Self::To(of) => Some(of),
            _ => None,
        }
    }

    pub fn is_unknown(&self) -> bool {
        *self == Self::Unknown
    }

    pub fn named(name: &str) -> Option<Self> {
        [Self::Int, Self::Float, Self::Bool, Self::Str].into_iter().find(|t| t.to_string() == name)
    }

    pub fn class(&self) -> Option<ClassId> {
        match self {
            Self::Class(id, _) | Self::Bare(id, _) => Some(*id),
            _ => None,
        }
    }

    pub fn members(&self) -> &[Self] {
        match self {
            Self::Union(all) => all,
            only => std::slice::from_ref(only),
        }
    }

    pub fn union(members: impl IntoIterator<Item = Self>) -> Self {
        let mut found: Vec<Self> = Vec::new();
        for member in members {
            for one in member.members() {
                if *one != Self::Never {
                    one.add_to(&mut found);
                }
            }
        }
        if let Some(at) = found.iter().position(|one| *one == Self::None) {
            let none = found.remove(at);
            found.push(none);
        }
        match found.as_slice() {
            [] => Self::Never,
            [only] => only.clone(),
            _ => Self::Union(found.into()),
        }
    }

    pub fn without(&self, leaves: impl Fn(&Self) -> bool) -> Self {
        Self::union(self.members().iter().filter(|one| !leaves(one)).cloned())
    }

    pub fn is_bare(&self) -> bool {
        matches!(self, Self::None | Self::Int | Self::Float | Self::Bool | Self::Str)
    }

    pub fn is_register(&self) -> bool {
        matches!(
            self.plain(),
            Self::Int
                | Self::Float
                | Self::Bool
                | Self::Str
                | Self::None
                | Self::Never
                | Self::Unknown
                | Self::Raw(_)
                | Self::To(_)
        )
    }
}

fn listed(f: &mut fmt::Formatter<'_>, all: &[Type], between: &str) -> fmt::Result {
    for (at, one) in all.iter().enumerate() {
        write!(f, "{}{one}", if at > 0 { between } else { "" })?;
    }
    Ok(())
}

impl Display for FuncType {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("Callable[[")?;
        for (at, (mode, of)) in self.params.iter().enumerate() {
            let between = if at > 0 { ", " } else { "" };
            match mode {
                Mode::Read => write!(f, "{between}{of}")?,
                Mode::Change => write!(f, "{between}inout[{of}]")?,
                Mode::Keep => write!(f, "{between}own[{of}]")?,
            }
        }
        write!(f, "], {}]", self.result)
    }
}

impl Display for Type {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let plain = match self {
            Self::Int => "int",
            Self::Float => "float",
            Self::Bool => "bool",
            Self::Str => "str",
            Self::None => "None",
            Self::Never => "NoReturn",
            Self::Class(_, name) | Self::Bare(_, name) => name,
            _ => return self.shown_parts(f),
        };
        f.write_str(plain)
    }
}

impl Type {
    fn shown_parts(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Tuple(all) if all.is_empty() => f.write_str("tuple[()]"),
            Self::Tuple(all) => {
                f.write_str("tuple[")?;
                listed(f, all, ", ")?;
                f.write_str("]")
            }
            Self::Union(all) => listed(f, all, " | "),
            Self::Raw(of) => write!(f, "Raw[{of}]"),
            Self::Func(of) => write!(f, "{of}"),
            Self::Lent(of) | Self::To(of) => write!(f, "{of}"),
            Self::Part(part) => write!(f, "{part}"),
            _ => f.write_str("unknown"),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct FuncId(pub u32);

#[derive(Debug, Clone)]
pub enum Start {
    Empty,
    Literal(Literal),
    Value(usize),
}

#[derive(Debug, Clone)]
pub struct ParamType {
    pub name: Name,
    pub kind: Type,
    pub mode: Mode,
    pub passing: Passing,
    pub default: Option<Start>,
}

pub const HELD: &str = "$held";

#[derive(Debug, Clone)]
pub struct Signature {
    pub name: Name,
    pub symbol: Name,
    pub span: Span,
    pub params: Vec<ParamType>,
    pub result: Type,
    pub lends: bool,
    pub is_adapter: bool,
    pub is_rare: bool,
    pub lets_go: bool,
    pub captured: usize,
    pub is_native: bool,
    pub yields: bool,
    pub gives: Option<Arc<BTreeSet<Name>>>,
}

#[derive(Debug, Clone)]
pub struct Field {
    pub name: Name,
    pub kind: Type,
}

#[derive(Debug, Clone, Default)]
pub struct Class {
    pub name: Name,
    pub home: Option<Name>,
    pub fields: Vec<Field>,
    pub base: Option<ClassId>,
    pub is_open: bool,
    pub is_shared: bool,
    pub is_iterator: bool,
    pub is_manager: bool,
    pub is_holder: bool,
    pub is_function: bool,
    pub is_protocol: bool,
    pub is_mixed: bool,
    pub mixes: Vec<ClassId>,
    pub fits: Vec<ClassId>,
    pub borrows: bool,
    pub ends: Option<FuncId>,
    pub shows: Option<FuncId>,
    pub copies: Option<FuncId>,
    pub counts: Option<usize>,
    pub slots: Vec<Option<FuncId>>,
}

#[derive(Debug, Clone, Default)]
pub struct Classes(pub Vec<Class>);

impl std::ops::Index<ClassId> for Classes {
    type Output = Class;

    fn index(&self, id: ClassId) -> &Class {
        &self.0[syntax::diagnostics::large(id.0)]
    }
}

impl Classes {
    pub fn is_closure(&self, of: &Type) -> bool {
        let is_it = |class: ClassId| self[class].is_function;
        of.class().is_some_and(|class| is_it(class) || self[class].base.is_some_and(is_it))
    }

    pub fn may_be_closure(&self, of: &Type) -> bool {
        of.members().iter().any(|one| self.is_closure(one))
    }

    pub fn is_shared(&self, of: &Type) -> bool {
        match of {
            Type::Bare(id, _) => self[*id].is_shared && self[*id].counts.is_none(),
            Type::Class(id, _) => self[*id].is_shared,
            Type::Tuple(all) | Type::Union(all) => all.iter().all(|one| self.is_shared(one)),
            _ => true,
        }
    }

    pub fn needs_drop(&self, of: &Type) -> bool {
        match of.plain() {
            Type::Str | Type::Func(_) => true,
            Type::Class(id, _) | Type::Bare(id, _) => {
                let class = &self[*id];
                (class.is_open && matches!(of, Type::Class(..)))
                    || class.ends.is_some()
                    || class.fields.iter().any(|field| self.needs_drop(&field.kind))
            }
            Type::Tuple(all) => all.iter().any(|one| self.needs_drop(one)),
            Type::Union(all) => all.iter().any(|one| self.is_boxed(one) || self.needs_drop(one)),
            _ => false,
        }
    }

    pub fn borrows(&self, of: &Type) -> bool {
        match of {
            Type::Lent(_) | Type::To(_) => true,
            Type::Raw(of) => self.borrows(of),
            Type::Class(id, _) | Type::Bare(id, _) => self[*id].borrows,
            Type::Tuple(all) | Type::Union(all) => all.iter().any(|one| self.borrows(one)),
            _ => false,
        }
    }

    pub fn lends_from(&self, from: &Type, to: &Type) -> bool {
        let mut parts = Vec::new();
        self.parts(from, &mut parts);
        let owned: Vec<Type> = parts.iter().flat_map(|one| one.members().to_vec()).collect();
        parts.clear();
        self.parts(to, &mut parts);
        let lent = parts.iter().filter_map(Type::lent);
        lent.flat_map(|inner| inner.members()).any(|one| *one != Type::None && owned.contains(one))
    }

    fn is_near(&self, one: &Type, wanted: &Type) -> bool {
        match (one.class(), wanted.class()) {
            (Some(one), Some(wanted)) => self.is_below(one, wanted) || self.is_below(wanted, one),
            _ => one == wanted,
        }
    }

    pub fn may_own(&self, from: &Type, part: &Type) -> bool {
        let mut parts = Vec::new();
        self.parts(from, &mut parts);
        let owned = parts.iter().flat_map(|one| one.members());
        owned.into_iter().any(|one| part.members().iter().any(|wanted| self.is_near(one, wanted)))
    }

    pub fn may_lend(&self, from: &Type, to: &Type, is_part: bool) -> bool {
        let mut parts = Vec::new();
        self.parts(to, &mut parts);
        let lent = parts.iter().filter_map(Type::lent).chain(is_part.then_some(to));
        let wanted: Vec<&Type> = lent.flat_map(Type::members).filter(|one| **one != Type::None).collect();
        let is_closed = |one: &Type| self.is_closure(one) || matches!(one, Type::Func(_));
        wanted.is_empty()
            || self.reaches(vec![from.clone()], |one| {
                is_closed(one) || self.borrows(one) || wanted.iter().any(|part| self.is_near(one, part))
            })
    }

    pub fn may_hold(&self, from: &Type, part: &Type) -> bool {
        let mut parts = Vec::new();
        self.parts(from, &mut parts);
        parts.iter().any(|one| one.members().contains(part))
    }

    fn parts(&self, of: &Type, seen: &mut Vec<Type>) {
        if seen.contains(of) {
            return;
        }
        seen.push(of.clone());
        match of {
            Type::Raw(of) => self.parts(of, seen),
            Type::Tuple(all) | Type::Union(all) => all.iter().for_each(|one| self.parts(one, seen)),
            Type::Class(id, _) | Type::Bare(id, _) => {
                self[*id].fields.iter().for_each(|field| self.parts(&field.kind, seen));
            }
            _ => {}
        }
    }

    pub fn is_iterator(&self, of: &Type) -> bool {
        of.class().is_some_and(|id| self[id].is_iterator)
    }

    pub fn holds_on(&self, of: &Type) -> bool {
        of.class().is_some_and(|id| self[id].is_iterator || self[id].is_holder)
    }

    pub fn points(&self, of: &Type) -> bool {
        let fields = of.class().map_or(&[][..], |id| &self[id].fields);
        fields.iter().any(|field| matches!(field.kind, Type::Raw(_)))
    }

    pub fn is_deep(&self, of: &Type) -> bool {
        self.turns_to(self.kept_by(of), of) && !self.is_guarded_below(of)
    }

    fn turns_to(&self, from: Vec<Type>, of: &Type) -> bool {
        self.reaches(from, |one| one == of)
    }

    fn is_guarded_below(&self, of: &Type) -> bool {
        let is_raw = |kind: &Type| matches!(kind, Type::Raw(_));
        let is_guard = |one: &Type| {
            matches!(one, Type::Class(..))
                && !self.kept_by(one).iter().any(is_raw)
                && self.turns_to(self.kept_by(one), one)
        };
        let is_open = matches!(of, Type::Class(id, _) if self[*id].is_open);
        let holds = |kind: &Type| match kind {
            Type::Raw(one) if is_guard(one) => true,
            kind => !self.turns_to(vec![kind.clone()], of),
        };
        !is_open && self.kept_by(of).iter().all(holds)
    }

    pub fn reaches(&self, mut waiting: Vec<Type>, is_wanted: impl Fn(&Type) -> bool) -> bool {
        let mut seen = Vec::new();
        while let Some(one) = waiting.pop() {
            if is_wanted(&one) {
                return true;
            }
            if !seen.contains(&one) {
                waiting.extend(self.kept_by(&one));
                seen.push(one);
            }
        }
        false
    }

    pub fn may_enter(&self, of: &Type) -> bool {
        self.reaches(vec![of.clone()], |one| match one {
            Type::Class(id, _) | Type::Bare(id, _) => {
                self[*id].is_function || self[*id].is_open || self[*id].borrows
            }
            Type::Func(..) => true,
            one => self.borrows(one),
        })
    }

    fn kinds_in(&self, id: ClassId) -> Vec<Type> {
        self[id].fields.iter().map(|field| field.kind.clone()).collect()
    }

    fn kept_by(&self, of: &Type) -> Vec<Type> {
        match of {
            Type::Raw(of) => vec![(**of).clone()],
            Type::Tuple(all) | Type::Union(all) => all.to_vec(),
            Type::Class(id, _) if self[*id].is_open => {
                let ids = (0..self.0.len()).map(|at| ClassId(syntax::diagnostics::small(at)));
                ids.filter(|at| self.is_below(*at, *id)).flat_map(|at| self.kinds_in(at)).collect()
            }
            Type::Class(id, _) | Type::Bare(id, _) => self.kinds_in(*id),
            _ => Vec::new(),
        }
    }

    pub fn is_boxed(&self, member: &Type) -> bool {
        let is_inline = member.class().is_some() && self.bare(member) == *member;
        is_inline && self.holds(member, member, &mut Vec::new())
    }

    pub fn is_within_itself(&self, id: ClassId) -> bool {
        let mut waiting = self.kinds_in(id);
        let mut seen = Vec::new();
        while let Some(of) = waiting.pop() {
            match &of {
                Type::Tuple(all) => waiting.extend(all.iter().cloned()),
                Type::Union(all) => waiting.extend(all.iter().filter(|one| !self.is_boxed(one)).cloned()),
                Type::Class(other, _) if !self[*other].is_open => {
                    if *other == id {
                        return true;
                    }
                    if !seen.contains(other) {
                        seen.push(*other);
                        waiting.extend(self.kinds_in(*other));
                    }
                }
                _ => {}
            }
        }
        false
    }

    pub fn bare(&self, of: &Type) -> Type {
        match of {
            Type::Class(id, name) if self[*id].is_open => Type::Bare(*id, name.clone()),
            other => other.clone(),
        }
    }

    pub fn protocol_fields(&self) -> Vec<(ClassId, usize)> {
        let ids = (0..self.0.len()).map(|at| ClassId(syntax::diagnostics::small(at)));
        let protocols = ids.filter(|id| self.is_spread(*id));
        protocols.flat_map(|id| (0..self[id].fields.len()).map(move |at| (id, at))).collect()
    }

    fn holds(&self, of: &Type, wanted: &Type, seen: &mut Vec<ClassId>) -> bool {
        match of {
            Type::Union(all) if all.contains(wanted) => true,
            Type::Tuple(all) | Type::Union(all) => all.iter().any(|one| self.holds(one, wanted, seen)),
            Type::Class(id, _) | Type::Bare(id, _) => {
                let class = &self[*id];
                if seen.contains(id) || (class.is_open && matches!(of, Type::Class(..))) {
                    return false;
                }
                seen.push(*id);
                class.fields.iter().any(|field| self.holds(&field.kind, wanted, seen))
            }
            _ => false,
        }
    }
}
