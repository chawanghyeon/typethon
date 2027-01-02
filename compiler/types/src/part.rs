use std::fmt::{self, Display};
use std::sync::Arc;

use syntax::diagnostics::Span;
use syntax::{Literal, Name};

use crate::Type;

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Constant {
    Bool(bool),
    Int(i64),
    Str(Name),
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Which {
    Values(Vec<Constant>),
    Named(Name, Span),
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Part {
    pub of: Type,
    pub which: Which,
}

impl Constant {
    pub fn of(value: &Literal) -> Option<Self> {
        match value {
            Literal::Bool(value) => Some(Self::Bool(*value)),
            Literal::Int(value) => Some(Self::Int(*value)),
            Literal::Str(value) => Some(Self::Str(value.clone())),
            _ => None,
        }
    }

    pub fn literal(&self) -> Literal {
        match self {
            Self::Bool(value) => Literal::Bool(*value),
            Self::Int(value) => Literal::Int(*value),
            Self::Str(value) => Literal::Str(value.clone()),
        }
    }

    pub fn of_kind(of: &Type) -> Option<&Self> {
        match of.constants() {
            Some([only]) => Some(only),
            _ => None,
        }
    }
}

impl Display for Constant {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Bool(value) => f.write_str(if *value { "True" } else { "False" }),
            Self::Int(value) => write!(f, "{value}"),
            Self::Str(value) => write!(f, "'{value}'"),
        }
    }
}

impl Display for Part {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match &self.which {
            Which::Named(name, _) => f.write_str(name),
            Which::Values(all) => {
                f.write_str("Literal[")?;
                for (at, one) in all.iter().enumerate() {
                    write!(f, "{}{one}", if at > 0 { ", " } else { "" })?;
                }
                f.write_str("]")
            }
        }
    }
}

impl Part {
    fn joined(&self, other: &Self) -> Type {
        let (Which::Values(one), Which::Values(more)) = (&self.which, &other.which) else {
            return if self == other { Type::Part(Arc::new(self.clone())) } else { self.of.clone() };
        };
        let mut all = one.clone();
        all.extend(more.iter().filter(|value| !one.contains(value)).cloned());
        Type::values(all)
    }
}

impl Type {
    pub fn is_union_of(&self, holds: impl Fn(&Self) -> bool) -> bool {
        matches!(self, Self::Union(all) if all.iter().any(holds))
    }

    pub fn only_tuple(&self, sides: usize) -> Option<&[Self]> {
        let mut found = self.members().iter().filter_map(|one| match one {
            Self::Tuple(all) if all.len() == sides => Some(&**all),
            _ => None,
        });
        found.next().filter(|_| found.next().is_none())
    }

    pub fn values(all: Vec<Constant>) -> Self {
        let of = match all.first() {
            Some(Constant::Bool(_)) => Self::Bool,
            Some(Constant::Int(_)) => Self::Int,
            Some(Constant::Str(_)) => Self::Str,
            None => return Self::Never,
        };
        Self::Part(Arc::new(Part { of, which: Which::Values(all) }))
    }

    pub fn constants(&self) -> Option<&[Constant]> {
        match self {
            Self::Part(part) => match &part.which {
                Which::Values(all) => Some(all),
                Which::Named(..) => None,
            },
            _ => None,
        }
    }

    pub fn plain(&self) -> &Self {
        match self {
            Self::Part(part) => &part.of,
            _ => self,
        }
    }

    pub fn is_part_of(&self, wanted: &Self) -> bool {
        match (self.constants(), wanted.constants()) {
            (Some(all), Some(wanted)) => all.iter().all(|one| wanted.contains(one)),
            _ => self == wanted,
        }
    }

    pub(crate) fn add_to(&self, found: &mut Vec<Self>) {
        let (Self::Part(_) | Self::Int | Self::Float | Self::Bool | Self::Str) = self else {
            if !found.contains(self) {
                found.push(self.clone());
            }
            return;
        };
        match found.iter_mut().find(|one| one.plain() == self.plain()) {
            Some(known) => {
                *known = match (&*known, self) {
                    (Self::Part(one), Self::Part(other)) => one.joined(other),
                    _ => self.plain().clone(),
                }
            }
            None => found.push(self.clone()),
        }
    }
}
