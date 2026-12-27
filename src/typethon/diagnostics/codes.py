import re
from enum import StrEnum
from importlib.resources import files


class Code(StrEnum):
    INVALID_SYNTAX = "invalid-syntax"
    UNSUPPORTED_SYNTAX = "unsupported-syntax"
    LIMIT_EXCEEDED = "limit-exceeded"
    INTEGER_OVERFLOW = "integer-overflow"
    INVALID_ENTRY_POINT = "invalid-entry-point"
    INVALID_TOP_LEVEL = "invalid-top-level"
    MISSING_IMPORT = "missing-import"
    UNRESOLVED_IMPORT = "unresolved-import"
    INVALID_IMPORT = "invalid-import"
    DEPRECATED_ALIAS = "deprecated-alias"
    FORWARD_REFERENCE = "forward-reference"
    INVALID_TYPE_FORM = "invalid-type-form"
    MISSING_ANNOTATION = "missing-annotation"
    INVALID_CLASS_DEFINITION = "invalid-class-definition"
    SUBCLASS_AS_BASE = "subclass-as-base"
    INVALID_CONSTANT = "invalid-constant"
    NAME_CONFLICT = "name-conflict"
    UNRESOLVED_REFERENCE = "unresolved-reference"
    UNRESOLVED_ATTRIBUTE = "unresolved-attribute"
    INVALID_CALL = "invalid-call"
    INVALID_ARGUMENTS = "invalid-arguments"
    INVALID_ARGUMENT_TYPE = "invalid-argument-type"
    INVALID_ASSIGNMENT = "invalid-assignment"
    PACKAGE_OBJECT = "package-object"
    INVALID_RETURN_TYPE = "invalid-return-type"
    UNSUPPORTED_OPERATOR = "unsupported-operator"
    OPTIONAL_VALUE = "optional-value"
    IMPLICIT_TRUTHINESS = "implicit-truthiness"
    INVALID_INDEX = "invalid-index"
    INVALID_FORMAT = "invalid-format"
    MISMATCHED_TYPES = "mismatched-types"
    INVALID_KEY_TYPE = "invalid-key-type"
    INVALID_LOOP = "invalid-loop"
    INVALID_PATTERN = "invalid-pattern"
    NON_EXHAUSTIVE_MATCH = "non-exhaustive-match"
    UNREACHABLE_PATTERN = "unreachable-pattern"
    INVALID_RAISE = "invalid-raise"
    INVALID_EXCEPT = "invalid-except"
    SHARED_REFERENCE = "shared-reference"
    INVALID_COPY = "invalid-copy"
    MOVED_VALUE = "moved-value"
    UNBOUND_VARIABLE = "unbound-variable"
    MOVE_OUT_OF_BORROW = "move-out-of-borrow"
    READONLY_PARAMETER = "readonly-parameter"
    READONLY_GLOBAL = "readonly-global"
    BORROWED_MUTATION = "borrowed-mutation"
    BORROW_CONFLICT = "borrow-conflict"
    INVALID_INOUT = "invalid-inout"
    INVALID_EXPORT = "invalid-export"
    INVALID_GENERATOR = "invalid-generator"
    PINNED_ITERATOR = "pinned-iterator"
    INVALID_ASYNC = "invalid-async"
    LENT_FUNCTION = "lent-function"
    INVALID_GENERIC = "invalid-generic"


def explanation(code: Code) -> str:
    return files("typethon").joinpath("diagnostics", "explain", f"{code}.md").read_text()


def summary(code: Code) -> str:
    return re.split(r"(?<=\.) ", explanation(code).split("\n\n")[1])[0]
