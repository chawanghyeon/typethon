import ast
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from typethon.format_spec import FormatField
from typethon.lower import Keyed
from typethon.resolve import Bindings
from typethon.types import ClassT, Fields, Kind, Mode, OptT, SetT, Type


class LoopKind(Enum):
    RANGE = "range"
    STR = "str"
    ELEMENTS = "elements"
    VIEW = "view"
    ROWS = "rows"
    ENUMERATE = "enumerate"
    ZIP = "zip"
    ITEMS = "items"


class Destructure(Enum):
    SWAP = "swap"
    UNPACK = "unpack"


class Gather(Enum):
    LIST = "list"
    ANY = "any"
    ALL = "all"
    JOIN = "join"
    SET = "set"
    DICT = "dict"


class DictView(Enum):
    KEYS = "keys"
    VALS = "vals"


@dataclass(frozen=True)
class ForLoop:
    kind: LoopKind
    source: ast.expr
    backward: bool
    view: DictView | None = None


class Intrinsic(Enum):
    PRINT = "print"
    SWAP = "swap"
    LEN = "len"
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
    SQRT = "sqrt"
    SIN = "sin"
    COS = "cos"
    EXP = "exp"
    LOG = "log"
    APPEND = "append"
    POP = "pop"
    POP_AT = "pop_at"
    LIST_DEL = "list_del"
    INSERT = "insert"
    CLEAR = "clear"
    EXTEND = "extend"
    REVERSE = "reverse"
    SORT = "sort"
    LIST_INDEX = "list_index"
    LIST_COUNT = "list_count"
    LIST_REMOVE = "list_remove"
    COPY = "copy"
    GET = "get"
    DICT_GET = "dict_get"
    DICT_POP = "dict_pop"
    DICT_SET = "dict_set"
    DICT_INDEX = "dict_index"
    SET_ADD = "add"
    DISCARD = "discard"
    SET_REMOVE = "set_remove"
    SET_LIVE = "set_live"
    DICT_LIVE = "dict_live"
    FROZEN_SET = "frozen_set"
    SET_OF = "set_of"
    SET_ITEMS = "set_items"
    SET_NTH = "set_nth"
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
    STR_STEP = "str_step"
    LIST_STEP = "list_step"
    STR_NEXT = "str_next"
    LIST_SWAP = "list_swap"
    SPLIT = "split"
    REPR = "repr"
    RSPLIT = "rsplit"
    SPLITLINES = "splitlines"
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


GATHERED = {Gather.LIST: Intrinsic.APPEND, Gather.SET: Intrinsic.SET_ADD, Gather.DICT: Intrinsic.DICT_SET}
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
IN_PLACE = {Intrinsic.EXTEND, Intrinsic.LIST_REMOVE, *SET_CHANGES}


@dataclass(frozen=True)
class FnDef:
    name: str


CallTarget = Intrinsic | FnDef | ClassT | SetT


class Collect(ast.stmt):
    _fields = ("value",)
    value: ast.expr

    def __init__(self, target: str, value: ast.expr, mode: Gather, node: ast.AST) -> None:
        super().__init__()
        self.value = value
        self.target = target
        self.mode = mode
        ast.copy_location(self, node)

    def parts(self) -> list[ast.expr]:
        if self.mode is Gather.DICT:
            assert isinstance(self.value, ast.Tuple)
            return self.value.elts
        return [self.value]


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


@dataclass
class Func:
    name: str
    params: list[Param]
    ret: Type
    node: ast.FunctionDef
    vars: dict[str, Var] = field(default_factory=dict)
    mutable_borrows: set[str] = field(default_factory=set)
    owner: str | None = None
    decorator: str | None = None

    @property
    def receiver(self) -> bool:
        return self.owner is not None and self.decorator != "staticmethod"


@dataclass
class Class:
    name: str
    fields: dict[str, Type]
    node: ast.ClassDef
    defaults: dict[str, ast.expr] = field(default_factory=dict)


@dataclass
class Program:
    classes: dict[str, Class]
    class_order: list[str]
    funcs: dict[str, Func]
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    calls: dict[ast.Call, CallTarget]
    arguments: dict[ast.Call, list[ast.expr]]
    tuple_indexes: dict[ast.Subscript, int]
    destructures: dict[ast.Assign, Destructure]
    fresh_subscripts: set[ast.Subscript]
    wraps: dict[ast.expr, OptT]
    unwrapped: set[ast.Name]
    for_loops: dict[ast.For, ForLoop]
    truthy: set[ast.expr]
    comprehensions: dict[ast.expr, tuple[str, ast.For, Gather]]
    formats: dict[ast.FormattedValue, FormatField]
    receivers: set[ast.Call]
    frozen: set[ast.Set]
    bindings: Bindings
    keyed: dict[ast.Call, Keyed]
    exports: list[str] | None
    exceptions: dict[str, str] = field(default_factory=dict)
    postponed: bool = False

    def fields(self) -> Fields:
        return {name: c.fields for name, c in self.classes.items()}


class CheckContext(ABC):
    classes: dict[str, Class]
    funcs: dict[str, Func]
    exceptions: dict[str, str]
    bindings: Bindings
    keyed: dict[ast.Call, Keyed]
    exception_reads: set[ast.Name]
    handling: int

    @abstractmethod
    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type: ...

    @abstractmethod
    def condition(self, test: ast.expr) -> None: ...

    @abstractmethod
    def place_type(self, e: ast.expr) -> Type: ...

    @abstractmethod
    def is_variable_place(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def base_type(self, base: ast.expr) -> Type: ...

    @abstractmethod
    def variable_place(self, e: ast.expr) -> Type | None: ...

    @abstractmethod
    def unnarrowed(self, e: ast.expr) -> Type: ...

    @abstractmethod
    def current(self) -> Func: ...

    @abstractmethod
    def check_name(self, name: str, node: ast.AST) -> None: ...

    @abstractmethod
    def loop(self, body: list[ast.stmt]) -> None: ...

    @abstractmethod
    def block(self, body: list[ast.stmt]) -> None: ...

    @abstractmethod
    def stmt(self, s: ast.stmt) -> None: ...

    @abstractmethod
    def variable(self, target: ast.Name) -> tuple[Func, Var | None]: ...

    @abstractmethod
    def list_literal(self, e: ast.List | ast.Tuple, expected: Type | None) -> Type: ...

    def define_local(self, name: str, t: Type, spelling: str) -> None:
        self.current().vars[name] = Var(Kind.LOCAL, t, spelling)
