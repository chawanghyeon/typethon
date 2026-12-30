use std::fmt::{self, Display};

use syntax::diagnostics::Span;
use syntax::{Literal, Name, Passing};

#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub enum Type {
    Int,
    Float,
    Bool,
    Str,
    None,
    Unknown,
}

impl Type {
    pub fn is_number(&self) -> bool {
        matches!(self, Self::Int | Self::Float)
    }

    pub fn is_unknown(&self) -> bool {
        *self == Self::Unknown
    }

    pub fn named(name: &str) -> Option<Self> {
        [Self::Int, Self::Float, Self::Bool, Self::Str].into_iter().find(|t| t.to_string() == name)
    }
}

impl Display for Type {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::Int => "int",
            Self::Float => "float",
            Self::Bool => "bool",
            Self::Str => "str",
            Self::None => "None",
            Self::Unknown => "unknown",
        })
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct FuncId(pub u32);

#[derive(Debug, Clone)]
pub struct ParamType {
    pub name: Name,
    pub kind: Type,
    pub passing: Passing,
    pub default: Option<Literal>,
}

#[derive(Debug, Clone)]
pub struct Signature {
    pub name: Name,
    pub span: Span,
    pub params: Vec<ParamType>,
    pub result: Type,
}
