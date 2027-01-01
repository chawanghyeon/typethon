use types::natives;
use types::syntax::Many;
use types::syntax::diagnostics::{Code, Diagnostic};

use crate::world::World;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) struct Helper(&'static str);

impl Helper {
    pub(crate) const fn text(self) -> &'static str {
        self.0
    }
}

macro_rules! names {
    ($module:ident, $of:ty, $make:expr, $($name:ident = $text:expr,)*) => {
        pub(crate) mod $module {
            $(pub(crate) const $name: $of = $make($text);)*
            pub(crate) const ALL: &[&str] = &[$($text),*];
        }
    };
}

const fn plain(text: &'static str) -> &'static str {
    text
}

names! {
    functions, super::Helper, super::Helper,
    ANY_IS = "any_is",
    ANY_IS_KIND = "any_is_kind",
    ANY_KIND = "any_kind",
    ANY_MARKED = "any_marked",
    ANY_OF_DICT = "any_of_dict",
    ANY_OF_LIST = "any_of_list",
    ANY_OF_MANY = "any_of_many",
    ANY_OF_ROWS = "any_of_rows",
    ANY_OF_TABLE = "any_of_table",
    ANY_ROWS = "any_rows",
    ANY_TABLE = "any_table",
    ASCII_TEXT = "ascii_text",
    BIN_INT = "bin_int",
    BYTEARRAY_OF = "bytearray_of",
    BYTES_FROM = "bytes_from",
    BYTES_ZEROS = "bytes_zeros",
    CAUSE_ERROR = "cause_error",
    CHANGED_ROWS = "changed_rows",
    CHANGED_TABLE = "changed_table",
    CHECKED_LENGTH = "checked_length",
    CHECK_KEYWORDS = "check_keywords",
    CHECK_ROWS = "check_rows",
    CHR_INT = "chr_int",
    COUNT_FAULTS = "count_faults",
    ENTERED = "entered",
    ENTERED_WAIT = "entered_wait",
    ENTER_PART = "enter_part",
    EXCHANGED = super::natives::EXCHANGED,
    FAIL_CLOSED = "fail_closed",
    FAIL_EMPTY = "fail_empty",
    FAIL_FLOAT_BY_ZERO = "fail_float_by_zero",
    FAIL_INDEX = "fail_index",
    FAIL_INT_BY_ZERO = "fail_int_by_zero",
    FAIL_MODULO_BY_ZERO = "fail_modulo_by_zero",
    FAIL_NO_MEMBER = "fail_no_member",
    FAIL_NO_NAME = "fail_no_name",
    FAIL_STOPPED = "fail_stopped",
    FAIL_STOPPED_ASYNC = "fail_stopped_async",
    FAIL_STOPPED_EACH = "fail_stopped_each",
    FAIL_STOPPED_WAIT = "fail_stopped_wait",
    FAIL_TOO_BIG = "fail_too_big",
    FAIL_TOO_DEEP = "fail_too_deep",
    FAIL_UNASKED = "fail_unasked",
    FAIL_UNEVEN = "fail_uneven",
    FAIL_UNPACK = "fail_unpack",
    FINISH_FAULTS = "finish_faults",
    FLOAT_FLOORDIV = "float_floordiv",
    FLOAT_INT = "float_int",
    FLOAT_MOD = "float_mod",
    FLOAT_POW = "float_pow",
    FLOAT_TEXT = "float_text",
    FLOAT_TO_INT = "float_to_int",
    FLUSH_OUTPUT = "flush_output",
    FORMAT_FIXED = "format_fixed",
    FORMAT_PADDED = "format_padded",
    FORMAT_STR = "format_str",
    FROZEN = "frozen",
    HASH_DONE = "hash_done",
    HASH_GIVEN = "hash_given",
    HASH_MORE = "hash_more",
    HEX_INT = "hex_int",
    INT_DIV = "int_div",
    INT_FLOAT = "int_float",
    INT_LEFT = "int_left",
    INT_POW = "int_pow",
    INT_POW_MOD = "int_pow_mod",
    INT_RIGHT = "int_right",
    INT_TEXT = "int_text",
    JOIN_ERRORS = "join_errors",
    KEYS_AND = "keys_and",
    KEYS_AND_SET = "keys_and_set",
    KEYS_OR = "keys_or",
    KEYS_SUB = "keys_sub",
    KEYS_XOR = "keys_xor",
    KEY_COUNT = "key_count",
    KEY_DROPPED = "key_dropped",
    KEY_LIST = "key_list",
    KEY_MISSING = "key_missing",
    KEY_NOTED = "key_noted",
    KEY_SHOWN = "key_shown",
    LAST_WORDS = "last_words",
    LEAVE_PART = "leave_part",
    LEFT = "left",
    LEFT_BY = "left_by",
    LEFT_WAIT = "left_wait",
    NEVER_CALLED = "never_called",
    NEW_FAULTS = "new_faults",
    NOT_ORDERED = "not_ordered",
    NO_MORE = "no_more",
    OCT_INT = "oct_int",
    OPEN = "open",
    OPEN_BYTES = "open_bytes",
    ORD_STR = "ord_str",
    OS_ERROR = "os_error",
    OTHER_KEYWORDS = "other_keywords",
    PASSES = "passes",
    PERCENT_LETTER = "percent_letter",
    PERCENT_SPEC = "percent_spec",
    RANGE_AT = "range_at",
    RANGE_HOLDS = "range_holds",
    RANGE_LENGTH = "range_length",
    RANGE_TURNED = "range_turned",
    RAW_AT = "raw_at",
    RAW_IS = "raw_is",
    RAW_SPOT = super::natives::SPOT,
    RAW_TEXT_BYTES = "raw_text_bytes",
    RAW_TEXT_LETTERS = "raw_text_letters",
    RAW_WRAP_ADD = "raw_wrap_add",
    ROWS_AS = "rows_as",
    SAME_TEXT = "same_text",
    SEEN_INT = "seen_int",
    SEEN_NUMBER = "seen_number",
    SEEN_ROWS = "seen_rows",
    SEEN_TABLE = "seen_table",
    SET_XOR = "set_xor",
    STR_ADD = "str_add",
    STR_ADD_3 = "str_add_3",
    STR_ADD_4 = "str_add_4",
    STR_AT_SPOT = "str_at_spot",
    STR_ENCODE = "str_encode",
    STR_EXTEND = "str_extend",
    STR_HOLDS = "str_holds",
    STR_ITEM = "str_item",
    STR_LETTERS = "str_letters",
    STR_NEXT_SPOT = "str_next_spot",
    STR_SLICE = "str_slice",
    STR_TIMES = "str_times",
    STR_TO_FLOAT = "str_to_float",
    STR_TO_INT = "str_to_int",
    SWAPPED = super::natives::SWAPPED,
    TABLE_AS = "table_as",
    TEXT_ORDER = "text_order",
    THROWN_INTO = "thrown_into",
    THROWN_WAIT = "thrown_wait",
    TIMES_STR = "times_str",
    TO_BOOL = "to_bool",
    TO_DICT = "to_dict",
    TO_FLOAT = "to_float",
    TO_INT = "to_int",
    TO_LIST = "to_list",
    TO_MANY = "to_many",
    TO_NONE = "to_none",
    TO_PARTS = "to_parts",
    TO_SET = "to_set",
    TO_STR = "to_str",
    TUPLE_OF = "tuple_of",
    TUPLE_PLACE = "tuple_place",
    TURNED_ROWS = "turned_rows",
    WRITE_STR = "write_str",
}

names! {
    classes, &str, super::plain,
    ASSERTION_ERROR = "AssertionError",
    ASYNC_GENERATOR = "AsyncGenerator",
    BASE_EXCEPTION = "BaseException",
    BYTES = "bytes",
    CALLABLE = "Callable",
    CLAUSES = "Clauses",
    CLOSURE = "Closure",
    DICT = "dict",
    EXCEPTION = "Exception",
    FROZENSET = "frozenset",
    GENERATOR = "Generator",
    HELD = "Held",
    KEY_ERROR = "KeyError",
    LIST = "list",
    OPEN_FILE = "OpenFile",
    OS_ERROR = "OSError",
    SET = "set",
    STOP_ITERATION = "StopIteration",
    TEXT_MAKER = "TextMaker",
    TUPLE = "tuple",
    TYPED_KEYS = "TypedKeys",
}

names! {
    methods, &str, super::plain,
    ADD_BYTES = "add_bytes",
    ANSWER = "answer",
    APPEND = "append",
    ARRANGE = "arrange",
    AS_TABLE = "as_table",
    AT_SPOT = "at_spot",
    BEST_AT = "best_at",
    CURRENT = "current",
    DERIVE = "derive",
    FILL_SET = "fill_set",
    FLUSH = "flush",
    FOLDED = "folded",
    FORGET = "forget",
    GIVEN = "given",
    HAS_ANSWER = "has_answer",
    HAS_GIVEN = "has_given",
    IS_LIVE = "is_live",
    IS_NAMED = "is_named",
    IS_TEXT = "is_text",
    KEEPS = "keeps",
    LEFT = "left",
    MISSING = "missing",
    NEXT = "next",
    NEXT_SPOT = "next_spot",
    NODE = "node",
    ONLY_BYTE = "only_byte",
    OWNED_ITEMS = "owned_items",
    OWN_ITEMS = "own_items",
    OWN_SETSLICE = "own___setslice__",
    PUT = "put",
    PUT_FLOAT = "put_float",
    PUT_INT = "put_int",
    PUT_STR = "put_str",
    PUT_TEXT = "put_text",
    RAISES_AGAIN = "raises_again",
    REFUSE = "refuse",
    RESERVE = "reserve",
    SAME_SIZE = "same_size",
    SEEN = "seen",
    SET_BYTES = "set_bytes",
    SORT = "sort",
    SORTED_ORDER = "sorted_order",
    SPOTS = "spots",
    SPOT_BEFORE = "spot_before",
    START = "start",
    STARTS = "starts",
    STEP = "step",
    SURELY_LEFT = "surely_left",
    TAKEN = "taken",
    TAKES = "takes",
    TELLS = "tells",
    THAWED = "thawed",
    UPDATE_TABLE = "update_table",
    VALUE_AT = "value_at",
    WHOLE = "whole",
    WHOLE_NUMBER = "whole_number",
    WRITE = "write",
}

pub(crate) fn display(how: Many) -> (&'static str, &'static str) {
    match how {
        Many::Set => (classes::SET, "add"),
        Many::Dict => (classes::DICT, "__setitem__"),
        Many::List | Many::Each => (classes::LIST, methods::APPEND),
    }
}

impl World<'_> {
    pub(crate) fn names_known(&mut self) {
        if !cfg!(debug_assertions) {
            return;
        }
        let has_method = |name: &str| self.class_decls.iter().any(|class| class.method(name).is_some());
        let raw = &[natives::DROP, natives::END, natives::STEP, natives::THROW];
        let functions = functions::ALL.iter().chain(raw).filter(|name| self.library_function(name).is_none());
        let classes = classes::ALL.iter().filter(|name| self.library_class(name).is_none());
        let methods = methods::ALL.iter().filter(|name| !has_method(name));
        let lacked: Vec<&str> = functions.chain(classes).chain(methods).copied().collect();
        let span = self.input.program.span.at_start();
        for name in lacked {
            let text = format!("`library/` has no `{name}`, which the compiler names");
            self.errors.push(Diagnostic::new(Code::UnresolvedReference, span, text));
        }
    }
}
