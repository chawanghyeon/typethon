use std::fmt::{self, Display};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Code {
    BorrowConflict,
    BorrowedMutation,
    DeprecatedAlias,
    ForwardReference,
    ImplicitTruthiness,
    IntegerOverflow,
    InvalidArgumentType,
    InvalidArguments,
    InvalidAssignment,
    InvalidAsync,
    InvalidCall,
    InvalidClassDefinition,
    InvalidConstant,
    InvalidCopy,
    InvalidEntryPoint,
    InvalidExcept,
    InvalidExport,
    InvalidFormat,
    InvalidGenerator,
    InvalidIndex,
    InvalidInout,
    InvalidLoop,
    InvalidKeyType,
    InvalidPattern,
    InvalidRaise,
    InvalidReturnType,
    InvalidSyntax,
    InvalidTopLevel,
    InvalidTypeForm,
    LentFunction,
    LimitExceeded,
    MismatchedTypes,
    MissingAnnotation,
    MissingImport,
    MovedValue,
    MoveOutOfBorrow,
    NameConflict,
    NonExhaustiveMatch,
    OptionalValue,
    PinnedIterator,
    ReadonlyGlobal,
    ReadonlyParameter,
    SharedReference,
    SubclassAsBase,
    UnboundVariable,
    UnreachablePattern,
    UnresolvedAttribute,
    UnresolvedImport,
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
