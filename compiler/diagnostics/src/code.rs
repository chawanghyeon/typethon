use std::fmt::{self, Display};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Code {
    ImplicitTruthiness,
    IntegerOverflow,
    InvalidArgumentType,
    InvalidArguments,
    InvalidAssignment,
    InvalidCall,
    InvalidConstant,
    InvalidEntryPoint,
    InvalidLoop,
    InvalidReturnType,
    InvalidSyntax,
    InvalidTopLevel,
    InvalidTypeForm,
    MissingAnnotation,
    NameConflict,
    UnboundVariable,
    UnresolvedReference,
    UnsupportedOperator,
    UnsupportedSyntax,
}

impl Display for Code {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        for (at, letter) in format!("{self:?}").char_indices() {
            if letter.is_uppercase() && at > 0 {
                f.write_str("-")?;
            }
            write!(f, "{}", letter.to_ascii_lowercase())?;
        }
        Ok(())
    }
}
