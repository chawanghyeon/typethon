import ast
from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import cached_property

from typethon.diagnostics.errors import FileTop, Fix, Note, Span
from typethon.middle.bundle import Bundle
from typethon.middle.exceptions import Exceptions
from typethon.middle.format_spec import FormatField
from typethon.middle.function_names import CLASS_METHOD, INIT, SUPER, public, written_path
from typethon.middle.held_classes import boxed_classes
from typethon.middle.limits import Limit
from typethon.middle.types import (
    FLOAT,
    INFERRED,
    INT,
    STR,
    AsyncIterT,
    ClassRules,
    ClassT,
    CoroT,
    DynT,
    EnumT,
    Fields,
    FnT,
    IterT,
    Kind,
    ListT,
    Mode,
    NamedT,
    OpaqueT,
    OptT,
    SetT,
    TaskT,
    TupleT,
    Type,
    UnionT,
    diverges,
)
from typethon.syntax.astutil import placed, side_by_side, source_text, write_as
from typethon.syntax.scopes import SLOT
from typethon.syntax.statements import Stored
from typethon.syntax.walk import copied, walk


class Fresh:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self) -> str:
        self.count += 1
        return f"${self.count}"


class Taking(Enum):
    LISTS = "lists"
    DICTS = "dicts"
    HANDS_OUT = "hands out"
    READS = "reads"
    REST = "rest"
    EVERY_KEY = "every key"


Unfolded = dict[tuple[int | None, int], dict[str, str]]


@dataclass(frozen=True)
class Taken:
    at: ast.AST
    text: str
    source: str
    how: Taking


def taken_from(at: ast.AST, source: ast.expr, how: Taking) -> Taken:
    return Taken(at, source_text(at), source_text(source), how)


@dataclass
class Keyed:
    keys: ast.ListComp
    hidden: tuple[str, ast.expr] | None


class Bindings:
    def __init__(self) -> None:
        self.keys: dict[ast.Name, str] = {}
        self.handlers: dict[ast.ExceptHandler, str] = {}
        self.hidden: dict[ast.ExceptHandler, str] = {}

    def key(self, n: ast.Name) -> str:
        return self.keys.get(n) or vars(n).get(SLOT, n.id)

    def copied(self, e: ast.expr) -> ast.expr:
        made = copied(e)
        pairs = side_by_side(e, made)
        self.keys |= {b: self.key(a) for a, b in pairs if isinstance(a, ast.Name) and isinstance(b, ast.Name)}
        return made

    def rebinds(self, handler: ast.ExceptHandler) -> bool:
        key = self.handlers.get(handler)
        named = [] if key is None else self.names_in(handler.body, {key})
        return any(not isinstance(n.ctx, ast.Load) for n in named)

    def caught_by(self, e: ast.expr) -> ast.ExceptHandler | None:
        key = self.key(e) if isinstance(e, ast.Name) else None
        handler = next((h for h, given in self.handlers.items() if given == key), None)
        return None if handler is None or self.rebinds(handler) else handler

    def names_in(self, roots: Iterable[ast.AST], wanted: Container[str]) -> list[ast.Name]:
        return [n for root in roots for n in walk(root) if isinstance(n, ast.Name) and self.key(n) in wanted]

    def targets(self, target: ast.AST) -> set[str]:
        return {self.key(n) for n in walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}


class LoopKind(Enum):
    RANGE = "range"
    STR = "str"
    ELEMENTS = "elements"
    VIEW = "view"
    ROWS = "rows"
    ENUMERATE = "enumerate"
    ZIP = "zip"
    ITEMS = "items"
    MEMBERS = "members"
    ITERATOR = "iterator"
    CONSUME = "consume"


class Destructure(Enum):
    SWAP = "swap"
    UNPACK = "unpack"
    SPLIT = "split"
    TAKE = "take"
    ITEMS = "items"


class Gather(Enum):
    LIST = "list"
    FIRST = "first"
    ANY = "any"
    ALL = "all"
    JOIN = "join"
    SET = "set"
    DICT = "dict"
    SUM = "sum"
    MIN = "min"
    MAX = "max"
    POUR = "pour"
    MERGE = "merge"
    UNITE = "unite"


class DictView(Enum):
    KEYS = "keys"
    VALS = "vals"


@dataclass(frozen=True)
class ForLoop:
    kind: LoopKind
    source: ast.expr
    backward: bool
    view: DictView | None = None
    parts: tuple["ForLoop", ...] = ()
    strict: bool = False


class Intrinsic(Enum):
    PRINT = "print"
    SWAP = "swap"
    LEN = "len"
    COUNTED = "counted"
    INTERRUPT = "interrupt"
    ENUM_OF = "enum_of"
    ENUM_NAME = "enum_name"
    ENUM_VALUE = "enum_value"
    CLASS_NAME = "class_name"
    EXCEPTION_NAME = "exception_name"
    NONEMPTY = "nonempty"
    BOOL = "bool"
    STR = "str"
    INT = "int"
    FLOAT = "float"
    ABS = "abs"
    CHR = "chr"
    ORD = "ord"
    ROUND = "round"
    FLOOR = "floor"
    CEIL = "ceil"
    DIVMOD = "divmod"
    HEX = "hex"
    BIN = "bin"
    OCT = "oct"
    MIN = "min"
    MAX = "max"
    SORTED = "sorted"
    SUM = "sum"
    ANY = "any"
    ALL = "all"
    ANY_OF = "any_of"
    ALL_OF = "all_of"
    MIN_OF = "min_of"
    MAX_OF = "max_of"
    MIN_OR = "min_or"
    MAX_OR = "max_or"
    SORT_BY = "sort_by"
    SORTED_BY = "sorted_by"
    MIN_BY = "min_by"
    MAX_BY = "max_by"
    MIN_AT = "min_at"
    MAX_AT = "max_at"
    TRUNC = "trunc"
    HASH = "hash"
    AS_INTEGER_RATIO = "as_integer_ratio"
    POW_MOD = "pow_mod"
    APPEND = "append"
    APPEND_LENT = "append_lent"
    DICT_SET_LENT = "dict_set_lent"
    POP = "pop"
    POP_AT = "pop_at"
    LIST_DEL = "list_del"
    INSERT = "insert"
    CLEAR = "clear"
    EXTEND = "extend"
    ABSORB = "absorb"
    SPLICE = "splice"
    SPLICE_MOVE = "splice_move"
    LIST_DEL_SLICE = "list_del_slice"
    REVERSE = "reverse"
    SORT = "sort"
    LIST_INDEX = "list_index"
    LIST_INDEX_IN = "list_index_in"
    LIST_COUNT = "list_count"
    LIST_REMOVE = "list_remove"
    LIST_HAS = "list_has"
    VALUE_EQ = "value_eq"
    COPY = "copy"
    DEEPCOPY = "deepcopy"
    SHALLOW_COPY = "shallow_copy"
    GET = "get"
    DICT_GET = "dict_get"
    DICT_POP = "dict_pop"
    DICT_POP_OR = "dict_pop_or"
    DICT_POP_OPT = "dict_pop_opt"
    POPITEM = "popitem"
    DICT_UNION = "dict_union"
    DICT_MERGE = "dict_merge"
    UPDATE_PAIRS = "update_pairs"
    ABSORB_PAIRS = "absorb_pairs"
    DICT_SET = "dict_set"
    DICT_INDEX = "dict_index"
    SETDEFAULT = "setdefault"
    SET_ADD = "add"
    DISCARD = "discard"
    SET_REMOVE = "set_remove"
    SET_LIVE = "set_live"
    DICT_LIVE = "dict_live"
    FROZEN_SET = "frozen_set"
    LOOPED_SET = "looped_set"
    SET_OF = "set_of"
    KEY_SET = "key_set"
    KEYS_OR = "keys_or"
    KEYS_AND = "keys_and"
    KEYS_SUB = "keys_sub"
    KEYS_XOR = "keys_xor"
    TUPLE_OF = "tuple_of"
    NTH = "nth"
    SUM_STEP = "sum_step"
    SUM_END = "sum_end"
    MIN_STEP = "min_step"
    MAX_STEP = "max_step"
    MIN_END = "min_end"
    MAX_END = "max_end"
    FOLD_OR = "fold_or"
    UNION = "union"
    INTERSECTION = "intersection"
    DIFFERENCE = "difference"
    SYMMETRIC_DIFFERENCE = "symmetric_difference"
    UPDATE = "update"
    INTERSECTION_UPDATE = "intersection_update"
    DIFFERENCE_UPDATE = "difference_update"
    SYMMETRIC_DIFFERENCE_UPDATE = "symmetric_difference_update"
    ISSUBSET = "issubset"
    ISSUPERSET = "issuperset"
    ISDISJOINT = "isdisjoint"
    CONCAT = "concat"
    TUPLE_CONCAT = "tuple_concat"
    REPEAT = "repeat"
    RANGE_LEN = "range_len"
    RANGE_AT = "range_at"
    STR_PUSH = "str_push"
    STR_BUILD = "str_build"
    STR_INDEX = "str_index"
    STR_SLICE = "str_slice"
    LIST_SLICE = "list_slice"
    LIST_VIEW = "list_view"
    LIST_VIEW_TAKE = "list_view_take"
    ENTRIES_VIEW = "entries_view"
    LIST_SLICE_TAKE = "list_slice_take"
    LIST_SLICE_OUT = "list_slice_out"
    STR_STEP = "str_step"
    LIST_STEP = "list_step"
    STR_NEXT = "str_next"
    STR_LAST = "str_last"
    NEXT = "next"
    DELEGATED = "delegated"
    CALL = "call"
    YIELDED = "yielded"
    RETURNED = "returned"
    FINISHED = "finished"
    LIST_SWAP = "list_swap"
    SPLIT = "split"
    REPR = "repr"
    RSPLIT = "rsplit"
    SPLITLINES = "splitlines"
    TRANSLATE = "translate"
    PARTITION = "partition"
    RPARTITION = "rpartition"
    JOIN = "join"
    STRIP = "strip"
    LSTRIP = "lstrip"
    RSTRIP = "rstrip"
    STRIP_CHARS = "strip_chars"
    LSTRIP_CHARS = "lstrip_chars"
    RSTRIP_CHARS = "rstrip_chars"
    STARTSWITH = "startswith"
    ENDSWITH = "endswith"
    FIND = "find"
    COUNT = "count"
    INDEX = "index"
    ZFILL = "zfill"
    UPPER = "upper"
    LOWER = "lower"
    TITLE = "title"
    CAPITALIZE = "capitalize"
    SWAPCASE = "swapcase"
    CASEFOLD = "casefold"
    EXPANDTABS = "expandtabs"
    RFIND = "rfind"
    RINDEX = "rindex"
    REMOVEPREFIX = "removeprefix"
    REMOVESUFFIX = "removesuffix"
    LJUST = "ljust"
    LJUST_SPACE = "ljust_space"
    RJUST = "rjust"
    RJUST_SPACE = "rjust_space"
    CENTER = "center"
    CENTER_SPACE = "center_space"
    REPLACE = "replace"
    ISALPHA = "isalpha"
    ISDIGIT = "isdigit"
    ISDECIMAL = "isdecimal"
    ISALNUM = "isalnum"
    ISNUMERIC = "isnumeric"
    ISSPACE = "isspace"
    ISLOWER = "islower"
    ISUPPER = "isupper"
    ISTITLE = "istitle"
    ISASCII = "isascii"
    ISIDENTIFIER = "isidentifier"
    ISPRINTABLE = "isprintable"
    ENCODE = "encode"
    DECODE = "decode"
    ENCODE_NAMED = "encode_named"
    DECODE_NAMED = "decode_named"
    ENCODE_CODED = "encode_coded"
    DECODE_CODED = "decode_coded"
    BYTES = "bytes"
    BYTES_HEX = "bytes_hex"
    FROMHEX = "fromhex"
    THROW = "throw"
    OPEN_READ = "open_read"
    OPEN_DECODING = "open_decoding"
    OPEN_ENCODED = "open_encoded"
    OPEN_CODED = "open_coded"
    OPEN_DESCRIPTOR = "open_descriptor"
    OPEN_WRITE = "open_write"
    OPEN_APPEND = "open_append"
    OPEN_CREATE = "open_create"
    OPEN_READ_BYTES = "open_read_bytes"
    OPEN_WRITE_BYTES = "open_write_bytes"
    OPEN_APPEND_BYTES = "open_append_bytes"
    OPEN_CREATE_BYTES = "open_create_bytes"
    OPEN_UPDATE_BYTES = "open_update_bytes"
    INPUT = "input"
    STD_STREAM = "std_stream"
    FILE_READ = "file_read"
    FILE_READLINE = "file_readline"
    FILE_READLINES = "file_readlines"
    FILE_READLINES_BYTES = "file_readlines_bytes"
    FILE_READ_SOME = "file_read_some"
    FILE_READLINE_SOME = "file_readline_some"
    FILE_FILENO = "file_fileno"
    FILE_ISATTY = "file_isatty"
    FILE_READABLE = "file_readable"
    FILE_WRITABLE = "file_writable"
    FILE_SEEKABLE = "file_seekable"
    FILE_NAME = "file_name"
    FILE_WRITE = "file_write"
    FILE_CLOSE = "file_close"
    FILE_FLUSH = "file_flush"
    FILE_ENTER = "file_enter"
    FILE_NEXTLINE = "file_nextline"
    FILE_TELL = "file_tell"
    FILE_SEEK = "file_seek"
    FILE_SEEK_FROM = "file_seek_from"
    FILE_TRUNCATE = "file_truncate"
    FILE_TRUNCATE_TO = "file_truncate_to"
    SLEEP_OF = "sleep_of"
    SPAWN = "spawn"
    PREPARE = "prepare"
    RUN_LOOP = "run_loop"
    GATHER_OF = "gather_of"
    GATHER_LIST = "gather_list"
    JOIN_OF = "join_of"
    TASK_CANCEL = "task_cancel"
    TASK_DONE = "task_done"
    TASK_CANCELLED = "task_cancelled"
    ANEXT = "anext"
    ACLOSE = "aclose"
    EXC_ARGS = "exc_args"
    EXC_NOTES = "exc_notes"
    EXC_CAUSE = "exc_cause"
    EXC_CONTEXT = "exc_context"
    EXC_SUPPRESSED = "exc_suppressed"
    ADD_NOTE = "add_note"
    EXC_OF = "exc_of"
    EXC_MADE = "exc_made"
    EXC_ERRNO = "exc_errno"
    EXC_STRERROR = "exc_strerror"
    EXC_FILENAME = "exc_filename"
    EXC_CODE = "exc_code"
    EXC_MESSAGE = "exc_message"
    EXC_PARTS = "exc_parts"
    EXC_HELD = "exc_held"
    UNHANDLE = "unhandle"


GATHERED = {
    Gather.LIST: Intrinsic.APPEND,
    Gather.FIRST: Intrinsic.APPEND,
    Gather.SET: Intrinsic.SET_ADD,
    Gather.DICT: Intrinsic.DICT_SET,
}
FOLDED = {Gather.SUM: Intrinsic.SUM_STEP, Gather.MIN: Intrinsic.MIN_STEP, Gather.MAX: Intrinsic.MAX_STEP}
FOLD_ENDS = {Gather.SUM: Intrinsic.SUM_END, Gather.MIN: Intrinsic.MIN_END, Gather.MAX: Intrinsic.MAX_END}


def accumulator(mode: Gather, t: Type) -> Type:
    if mode in (Gather.MIN, Gather.MAX):
        return OptT(t)
    if mode is Gather.FIRST:
        return ListT(t)
    return TupleT((FLOAT, FLOAT)) if mode is Gather.SUM and t == FLOAT else t


SET_OPERATORS: dict[type[ast.operator], tuple[Intrinsic, Intrinsic]] = {
    ast.BitOr: (Intrinsic.UNION, Intrinsic.UPDATE),
    ast.BitAnd: (Intrinsic.INTERSECTION, Intrinsic.INTERSECTION_UPDATE),
    ast.Sub: (Intrinsic.DIFFERENCE, Intrinsic.DIFFERENCE_UPDATE),
    ast.BitXor: (Intrinsic.SYMMETRIC_DIFFERENCE, Intrinsic.SYMMETRIC_DIFFERENCE_UPDATE),
}
SET_METHODS = {
    **{i.value: i for pair in SET_OPERATORS.values() for i in pair},
    **{i.value: i for i in (Intrinsic.ISSUBSET, Intrinsic.ISSUPERSET, Intrinsic.ISDISJOINT)},
}
SET_CHAINS = {
    Intrinsic.UNION: Intrinsic.UPDATE,
    Intrinsic.INTERSECTION: Intrinsic.INTERSECTION_UPDATE,
    Intrinsic.DIFFERENCE: Intrinsic.DIFFERENCE_UPDATE,
}
SET_MANY = {*SET_CHAINS, *SET_CHAINS.values()}
SET_RESULTS = {Intrinsic.ISSUBSET, Intrinsic.ISSUPERSET, Intrinsic.ISDISJOINT}
SET_CHANGES = {pair[1] for pair in SET_OPERATORS.values()}
IN_PLACE = {
    Intrinsic.EXTEND,
    Intrinsic.ABSORB,
    Intrinsic.UPDATE_PAIRS,
    Intrinsic.ABSORB_PAIRS,
    Intrinsic.LIST_REMOVE,
    *SET_CHANGES,
}


@dataclass(frozen=True)
class FnDef:
    name: str
    virtual: bool = False


@dataclass(frozen=True)
class InstanceOf:
    cls: str
    always: bool = False
    optional: bool = False
    variants: tuple[int, ...] = ()
    ruled_out: tuple[int, ...] = ()
    never: bool = False


@dataclass(frozen=True)
class NewException:
    error: str


@dataclass(frozen=True)
class Extern:
    name: str


@dataclass(frozen=True)
class Inline:
    c: str
    limits: tuple[Limit | None, ...] = ()


@dataclass(frozen=True)
class DerivedFn:
    name: str
    given: tuple[int, ...] = ()
    types: tuple[Type, ...] = ()
    runs: bool = False
    words: tuple[str, ...] = ()
    reaches: tuple[str, ...] = ()


Native = Extern | Inline | DerivedFn
CallTarget = Intrinsic | FnDef | Native | InstanceOf | NewException | ClassT | SetT | EnumT | NamedT


@dataclass(eq=False)
class Rewrite:
    call: ast.expr
    negate: bool = False
    nonzero: bool = False
    length: bool = False
    before: Sequence[ast.NamedExpr] = ()


class Collect(ast.stmt):
    _fields = ("value",)
    value: ast.expr

    def __init__(self, target: str, value: ast.expr, mode: Gather, node: ast.AST) -> None:
        super().__init__()
        self.value = value
        self.target = target
        self.mode = mode
        self.limit: int | None = None
        placed(self, node)

    def parts(self) -> list[ast.expr]:
        if self.mode is Gather.DICT:
            assert isinstance(self.value, ast.Tuple)
            return self.value.elts
        return [self.value]


class Steps(ast.stmt):
    _fields = ("body",)
    body: list[ast.stmt]

    def __init__(self, body: list[ast.stmt], node: ast.AST) -> None:
        super().__init__()
        self.body = body
        placed(self, node)


class FunctionValue(ast.expr):
    _fields = ("captures",)
    captures: list[ast.expr]

    def __init__(
        self,
        func: str,
        captures: list[ast.expr],
        node: ast.AST,
        text: str,
        unstable: frozenset[str] = frozenset(),
    ) -> None:
        super().__init__()
        self.func = func
        self.captures = captures
        self.text = text
        self.unstable = unstable
        self.changed: frozenset[str] = frozenset()
        self.shared: frozenset[str] = frozenset()
        self.handed = False
        write_as(placed(self, node), ast.Name(text))


class NestedDef(ast.stmt):
    _fields = ("value",)
    value: FunctionValue

    def __init__(self, value: FunctionValue) -> None:
        super().__init__()
        self.value = value
        placed(self, value)


ONCE = "$once_"


DEFAULTED = "default"
UNSET = "none"
COMPLETED = "completed"


def completes(node: ast.FunctionDef, note: Note) -> None:
    vars(node)[COMPLETED] = note


def completion(node: ast.AST) -> Note | None:
    return vars(node).get(COMPLETED)


class ParamKind(Enum):
    POSITIONAL = "positional"
    PACKED = "packed"
    KEYWORD = "keyword"
    KWARGS = "kwargs"


@dataclass
class Var:
    kind: Kind
    type: Type
    name: str


@dataclass
class Param:
    name: str
    type: Type
    mode: Mode
    default: ast.expr | None = None
    kind: ParamKind = ParamKind.POSITIONAL
    captured: bool = False
    only: bool = False


def positional_params(params: list[Param]) -> list[Param]:
    return [p for p in params if p.kind is ParamKind.POSITIONAL]


def field_params(cls: "Class") -> list[Param]:
    return [Param(name, ft, Mode.OWN, cls.defaults.get(name)) for name, ft in cls.fields.items()]


def shown_params(params: list[Param], shown: Callable[[Param], str]) -> list[str]:
    stars = {ParamKind.PACKED: "*", ParamKind.KWARGS: "**"}
    out = [f"{stars.get(p.kind, '')}{shown(p)}" for p in params]
    kinds = [p.kind for p in params]
    if ParamKind.KEYWORD in kinds and ParamKind.PACKED not in kinds:
        out.insert(kinds.index(ParamKind.KEYWORD), "*")
    return out


@dataclass
class Func:
    name: str
    params: list[Param]
    ret: Type
    node: ast.FunctionDef
    vars: dict[str, Var] = field(default_factory=dict)
    mutable_borrows: set[str] = field(default_factory=set)
    changed: dict[str, ast.expr] = field(default_factory=dict)
    lent: set[str] = field(default_factory=set)
    lends: bool = False
    borrows: bool = False
    lendable: bool = False
    untyped_result: bool = False
    owner: str | None = None
    decorator: str | None = None
    type_args: dict[str, Type] = field(default_factory=dict)
    patterns: dict[str, ast.expr] = field(default_factory=dict)
    template: str | None = None
    recursive: bool = False
    lam: bool = False
    waiting: dict[str, tuple[ast.Name, ast.expr]] = field(default_factory=dict)

    @property
    def receiver(self) -> bool:
        return self.owner is not None and self.decorator != "staticmethod"

    @property
    def bound_first(self) -> str | None:
        if CLASS_METHOD in vars(self.node):
            return "cls"
        return "self" if self.receiver or self.name.endswith(".__init__") else None

    @property
    def generator(self) -> bool:
        return isinstance(self.ret, IterT)

    @property
    def may_borrow(self) -> bool:
        return self.lendable and not self.generator and not self.lam

    @property
    def coroutine(self) -> bool:
        return isinstance(self.ret, CoroT)

    @property
    def asynchronous(self) -> bool:
        return isinstance(self.ret, CoroT | AsyncIterT)

    @property
    def returned(self) -> Type:
        return self.ret.result if isinstance(self.ret, CoroT | IterT) else self.ret

    @property
    def unsettled(self) -> bool:
        return self.returned == INFERRED or (isinstance(self.ret, IterT) and self.ret.item == INFERRED)

    @property
    def signature(self) -> tuple[object, ...]:
        return (
            *((p.type, p.mode, diverges(p.type)) for p in self.params[1:]),
            self.params[0].mode,
            self.ret,
            self.lends,
        )

    def stands_for(self, want: "Func") -> bool:
        return self.signature == want.signature and (diverges(self.ret) or not diverges(want.ret))

    @property
    def positional(self) -> int:
        return sum(p.kind is ParamKind.POSITIONAL for p in self.params)

    @property
    def dispatchable(self) -> bool:
        method = self.name.rpartition(".")[2]
        plain = (
            SUPER not in method[1:]
            and method != "__init__"
            and not self.generator
            and not self.coroutine
            and self.template is None
        )
        return self.receiver and self.params[0].mode is not Mode.OWN and plain

    @property
    def qualified(self) -> str:
        return written_path(self.name, self.node)


@dataclass
class Class:
    name: str
    fields: dict[str, Type]
    node: ast.ClassDef
    defaults: dict[str, ast.expr] = field(default_factory=dict)
    dataclass: bool = True
    base: str | None = None
    frozen: bool = False
    factories: dict[str, ast.expr] = field(default_factory=dict)
    keyword_only: set[str] = field(default_factory=set)
    abstract: tuple[str, ...] = ()
    thrown: bool = False
    eq: bool = True
    order: bool = False
    uncompared: set[str] = field(default_factory=set)
    unshown: set[str] = field(default_factory=set)
    read_only: set[str] = field(default_factory=set)
    typed: bool = False
    protocol: bool = False
    protocols: set[str] = field(default_factory=set)
    dataclass_above: bool = False

    @property
    def by_fields(self) -> bool:
        return self.dataclass or self.dataclass_above


@dataclass(frozen=True)
class ClassTools:
    methods: dict[str, str] = field(default_factory=dict)
    properties: dict[str, str] = field(default_factory=dict)
    aliases: dict[str, str] = field(default_factory=dict)
    statics: dict[str, str] = field(default_factory=dict, compare=False)
    text: str = ""
    value: str = ""
    shown: tuple[str, ...] = ()
    written: tuple[str, ...] = ()


@dataclass(frozen=True)
class Enumeration:
    name: str
    members: tuple[str, ...]
    values: tuple[int | str, ...]
    node: ast.ClassDef = field(compare=False, repr=False)
    mixin: str = ""
    prints_value: bool = False
    tools: ClassTools = field(default_factory=ClassTools, compare=False, repr=False)
    doc: str | None = field(default=None, compare=False, repr=False)

    def value_type(self) -> Type:
        return STR if isinstance(self.values[0], str) else INT

    def written_values(self) -> tuple[int | str, ...]:
        held = dict(zip(self.members, self.values, strict=True))
        return tuple(held[name] for name in self.tools.written) or self.values

    def stands_for(self, expected: Type | None) -> bool:
        return self.prints_value and expected == self.value_type()

    @property
    def data(self) -> bool:
        return bool(self.tools.value)


@dataclass(frozen=True)
class Once:
    objects: Sequence[tuple[ast.expr, ...]] = ()
    keys: Sequence[tuple[ast.expr, ...]] = ()
    changed: bool = True


@dataclass(frozen=True)
class Definitions:
    funcs: dict[str, Func] = field(default_factory=dict)
    classes: dict[str, Class] = field(default_factory=dict)
    written: frozenset[str] = frozenset()


@dataclass
class Program:
    classes: dict[str, Class]
    class_order: list[str]
    funcs: dict[str, Func]
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    calls: dict[ast.Call, CallTarget]
    arguments: dict[ast.Call, list[ast.expr]]
    tuple_indexes: dict[ast.Attribute | ast.Subscript, int]
    tuple_slices: dict[ast.Subscript, tuple[int, ...]]
    destructures: dict[ast.Assign, Destructure]
    fresh_subscripts: set[ast.Subscript]
    wraps: dict[ast.expr, OptT | UnionT]
    unwrapped: dict[ast.expr, Type]
    absent: set[ast.expr]
    nothing: set[ast.expr]
    for_loops: dict[ast.For, ForLoop]
    truthy: set[ast.expr]
    comprehensions: dict[ast.expr, tuple[str, ast.stmt, Gather]]
    formats: dict[ast.FormattedValue, FormatField]
    receivers: set[ast.Call]
    frozen: set[ast.Set]
    bindings: Bindings
    keyed: dict[ast.Call, Keyed]
    entered: set[ast.Subscript]
    raises: dict[ast.Raise, tuple[str, ast.expr | None]]
    catches: dict[ast.ExceptHandler, tuple[str, ...]]
    exports: list[str] | None
    constants: dict[str, tuple[Type, ast.expr]] = field(default_factory=dict)
    exceptions: Exceptions = field(default_factory=lambda: Exceptions({}))
    runs_first: tuple[str, ...] = (INIT,)
    thrown: dict[ast.Raise, str] = field(default_factory=dict)
    postponed: bool = False
    held_by_python: dict[str, ast.stmt] = field(default_factory=dict)
    boxes: dict[ast.expr, DynT] = field(default_factory=dict)
    views: dict[ast.expr, OptT | DynT | UnionT | FnT] = field(default_factory=dict)
    lookups: set[ast.expr] = field(default_factory=set)
    boxings: set[tuple[str, str]] = field(default_factory=set)
    walked: dict[str, str] = field(default_factory=dict)
    enums: dict[str, Enumeration] = field(default_factory=dict)
    members: dict[ast.Attribute, int] = field(default_factory=dict)
    records: dict[str, tuple[NamedT, list[ast.expr | None]]] = field(default_factory=dict)
    lifted_records: dict[str, ast.ClassDef] = field(default_factory=dict)
    copies: dict[ast.FunctionDef, Note] = field(default_factory=dict)
    rewrites: dict[ast.expr, Rewrite] = field(default_factory=dict)
    truths: dict[ast.expr, Rewrite] = field(default_factory=dict)
    reflected: set[ast.Call] = field(default_factory=set)
    once: dict[ast.stmt | ast.expr, Once] = field(default_factory=dict)
    value_reads: dict[ast.expr, Type] = field(default_factory=dict)
    opened: set[ast.expr] = field(default_factory=set)
    taken_in: set[ast.expr] = field(default_factory=set)
    json_calls: dict[ast.expr, Intrinsic | Extern | DerivedFn] = field(default_factory=dict)
    scopes: dict[ast.Try, int] = field(default_factory=dict)
    lent_items: set[ast.expr] = field(default_factory=set)
    taken_slices: set[ast.expr] = field(default_factory=set)
    recut: set[ast.expr] = field(default_factory=set)
    bound_values: dict[ast.expr, FunctionValue] = field(default_factory=dict)
    causes: dict[ast.Raise, ast.expr | None] = field(default_factory=dict)
    guards: dict[ast.ExceptHandler, ast.Call] = field(default_factory=dict)
    crossed: dict[Type, ast.expr] = field(default_factory=dict)
    silent: dict[str, Fix] = field(default_factory=dict)
    class_rules: Mapping[str, ClassRules] = field(default_factory=dict)
    generic: Definitions = field(default_factory=Definitions)

    @cached_property
    def hosted(self) -> bool:
        waiting = [f for f in self.funcs.values() if f.coroutine]
        offered = [f.name for f in waiting if public(f.name) and (f.owner or f.name) in self.written]
        shown = [name for name in offered if self.exports is None or "." in name or name in self.exports]
        opened = any(isinstance(t, OpaqueT) and t.rules.open for t in self.types.values())
        return self.imported and bool(shown or (waiting and (opened or self.starts_tasks())))

    def starts_tasks(self) -> bool:
        written = [f for f in self.funcs.values() if not f.coroutine and f.name.partition(".")[0] in self.written]
        inside = (e for f in written for e in walk(f.node) if isinstance(e, ast.expr))
        return any(isinstance(self.types.get(e), TaskT) for e in inside)

    @cached_property
    def interruptible(self) -> bool:
        return self.imported or any(
            {"KeyboardInterrupt", "BaseException"} & {*names} for names in self.catches.values()
        )

    def coroutine_cycles(self) -> set[str]:
        graph = {
            f.name: {
                t.name
                for n in walk(f.node)
                if isinstance(n, ast.Call) and isinstance(t := self.calls.get(n), FnDef) and t.name in self.funcs
                if self.funcs[t.name].coroutine
            }
            for f in self.funcs.values()
            if f.coroutine
        }
        cyclic: set[str] = set()
        for name in graph:
            seen, todo = set[str](), list(graph[name])
            while todo:
                at = todo.pop()
                if at not in seen:
                    seen.add(at)
                    todo += graph.get(at, ())
            if name in seen:
                cyclic.add(name)
        return cyclic

    hooks: tuple[str, ...] = ()
    shown_as: dict[str, str] = field(default_factory=dict)
    serves: bool = False
    guard: ast.stmt | None = None
    imported: bool = False
    stored: dict[Span, Stored] = field(default_factory=dict)
    kept: dict[str, object] = field(default_factory=dict)
    written: set[str] = field(default_factory=set)
    files: dict[int, FileTop] = field(default_factory=dict)
    docs: dict[str, str | None] = field(default_factory=dict)
    renames: dict[str, str] = field(default_factory=dict)
    unfolded: Unfolded = field(default_factory=dict)
    ending: dict[str, int] = field(default_factory=dict)
    emptied: set[str] = field(default_factory=set)
    class_names: dict[str, str] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)
    bundle: Bundle = field(default_factory=Bundle)

    def with_definitions(self) -> "Program":
        return replace(self, funcs=self.funcs | self.generic.funcs, classes=self.classes | self.generic.classes)

    def notes(self) -> dict[str, Note]:
        return {name: self.copies[f.node] for name, f in self.funcs.items() if f.node in self.copies}

    def fields(self) -> Fields:
        return {name: c.fields for name, c in self.classes.items()}

    def compared(self) -> Fields:
        return {name: {f: t for f, t in c.fields.items() if f not in c.uncompared} for name, c in self.classes.items()}

    def open_classes(self) -> list[str]:
        bases = {held.base for held in self.classes.values()}
        return [name for name, held in self.classes.items() if held.protocol or name in bases]

    def boxed(self) -> set[str]:
        return boxed_classes(self.fields())

    def thrown_into(self) -> set[str]:
        thrown = [self.types[call.args[0]] for call, target in self.calls.items() if target is Intrinsic.THROW]
        return {t.func for t in thrown if isinstance(t, IterT)}

    def chain(self, name: str) -> list[str]:
        base = self.classes[name].base
        return [name] if base is None else [name, *self.chain(base)]

    def class_ranges(self) -> dict[str, tuple[int, int]]:
        order: list[str] = []
        ranges: dict[str, tuple[int, int]] = {}

        def visit(name: str) -> None:
            order.append(name)
            for child in [c for c, k in self.classes.items() if k.base == name]:
                visit(child)
            ranges[name] = (order.index(name), len(order))

        for name in [c for c, k in self.classes.items() if k.base is None]:
            visit(name)
        return ranges
