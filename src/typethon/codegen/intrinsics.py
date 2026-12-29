from collections.abc import Callable
from functools import partial

from typethon.codegen.c_names import ctype, mangle, printed_name, shown_apart
from typethon.codegen.coroutines import ASYNC_INTRINSICS
from typethon.codegen.error_codes import error_code
from typethon.codegen.exceptions import EXCEPTION_RENDERS
from typethon.codegen.values import duplicate, live_entry
from typethon.middle.conversions import (
    CONVERSIONS,
    STR_CASES,
    STR_PREDICATES,
    conversion,
    shown,
)
from typethon.middle.format_spec import FLOAT_TYPES, FormatField
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.limits import C_INT, Limit
from typethon.middle.program import SET_CHAINS, SET_METHODS
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    INT_MIN,
    NONE,
    NUMBERS,
    STR,
    BoxFnT,
    DictT,
    FrozenSetT,
    ListT,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    is_copy,
    may_be_empty,
    parts_of,
    summed,
    zero_is_false,
)


def c_string(s: str | bytes) -> tuple[str, int]:
    data = s if isinstance(s, bytes) else s.encode()
    body = "".join(chr(c) if 32 <= c < 127 and chr(c) not in '"\\?' else f"\\{c:03o}" for c in data)
    return f'"{body}"', len(data)


def narrowed(arg: str, limit: Limit | None) -> str:
    return arg if limit is None else f"({limit.c}){arg}"


def beyond_limit(arg: str, limit: Limit, line: int | str) -> str:
    low, high = constant(limit.low), constant(limit.high)
    below, above = c_string(limit.below)[0], c_string(limit.above)[0]
    return f"tt_beyond({arg}, {low}, {high}, {error_code(limit.error)}, {below}, {above}, {line})"


def constant(v: object) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return "INT64_MIN" if v == INT_MIN else f"INT64_C({v})"
    if isinstance(v, float):
        text = repr(v)
        special = {"inf": "HUGE_VAL", "-inf": "(-HUGE_VAL)", "nan": "NAN"}
        if text in special:
            return special[text]
        return text if any(c in text for c in ".e") else text + ".0"
    assert isinstance(v, str | bytes)
    literal, n = c_string(v)
    return f"tt_{'bytes' if isinstance(v, bytes) else 'str'}_new({literal}, {n})"


def number_constant(t: Type, v: object) -> str:
    return constant(float(v) if t == FLOAT and isinstance(v, int) else v)


TEMPLATES: dict[Intrinsic, str] = {
    Intrinsic.APPEND: "tt_push_{m}({0}, {1})",
    Intrinsic.APPEND_LENT: "tt_hold_{m}({0}, *{1})",
    Intrinsic.DICT_SET_LENT: "tt_set_lent_{m}({0}, {1}, *{2})",
    Intrinsic.POP: "tt_pop_{m}({0}, {line})",
    Intrinsic.POP_AT: "tt_pop_at_{m}({0}, {1}, ({0})->len ? TT_POP_RANGE : TT_POP_EMPTY, {line})",
    Intrinsic.LIST_DEL: "tt_pop_at_{m}({0}, {1}, TT_LIST_STORE, {line})",
    Intrinsic.INSERT: "tt_insert_{m}({0}, {1}, {2})",
    Intrinsic.CLEAR: "tt_clear_{m}({0})",
    Intrinsic.EXTEND: "tt_extend_{m}({0}, {1})",
    Intrinsic.ABSORB: "tt_absorb_{m}({0}, {1})",
    Intrinsic.SPLICE: "tt_splice_{m}({0}, {1}, {2}, {3}, {4}, {5}, {line})",
    Intrinsic.SPLICE_MOVE: "tt_splice_move_{m}({0}, {1}, {2}, {3}, {4}, {5}, {line})",
    Intrinsic.LIST_DEL_SLICE: "tt_delete_{m}({0}, {1}, {2}, {3}, {4}, {line})",
    Intrinsic.LIST_INDEX: "tt_index_{m}({0}, {1}, {line})",
    Intrinsic.LIST_INDEX_IN: "tt_index_in_{m}({0}, {1}, {2}, {3}, {line})",
    Intrinsic.LIST_COUNT: "tt_count_{m}({0}, {1})",
    Intrinsic.LIST_HAS: "tt_in_{m}({0}, {1})",
    Intrinsic.LIST_REMOVE: "tt_remove_{m}({0}, {1}, {line})",
    Intrinsic.GET: "tt_get_{m}({0}, {1}, {2})",
    Intrinsic.DICT_GET: "tt_dget_{m}({0}, {1})",
    Intrinsic.DICT_POP: "tt_dpop_{key}({0}, {1}, {line})",
    Intrinsic.DICT_POP_OR: "tt_dpopd_{m}({0}, {1}, {2})",
    Intrinsic.DICT_POP_OPT: "tt_dpopo_{m}({0}, {1})",
    Intrinsic.POPITEM: "tt_popitem_{m}({0}, {line})",
    Intrinsic.DICT_UNION: "tt_union_{m}({0}, {1})",
    Intrinsic.DICT_MERGE: "tt_merge_{m}({0}, {1})",
    Intrinsic.UPDATE_PAIRS: "tt_extend_pairs_{m}({0}, {1})",
    Intrinsic.ABSORB_PAIRS: "tt_absorb_pairs_{m}({0}, {1})",
    Intrinsic.SET_ADD: "tt_add_{m}({0}, {1})",
    Intrinsic.DISCARD: "tt_discard_{m}({0}, {1})",
    Intrinsic.SET_REMOVE: "tt_remove_{key}({0}, {1}, {line})",
    Intrinsic.SET_LIVE: "(({0})->live[{1}] == 1)",
    Intrinsic.DICT_LIVE: live_entry("{0}", "{1}"),
    Intrinsic.FROZEN_SET: "tt_frozen_{m}({0})",
    Intrinsic.LOOPED_SET: "tt_looped_{m}({0})",
    Intrinsic.MIN_STEP: "tt_min_step_{m}({0}, {1})",
    Intrinsic.MAX_STEP: "tt_max_step_{m}({0}, {1})",
    Intrinsic.MIN_END: "tt_min_end_{m}({0}, {line})",
    Intrinsic.MAX_END: "tt_max_end_{m}({0}, {line})",
    Intrinsic.FOLD_OR: "tt_or_{m}({0}, {1})",
    Intrinsic.SUM_END: "tt_fsum_end({0}.f0, {0}.f1)",
    Intrinsic.PARTITION: "tt_str_partition({0}, {1}, {line})",
    Intrinsic.RPARTITION: "tt_str_rpartition({0}, {1}, {line})",
    Intrinsic.JOIN: "tt_str_join({0}, ({1})->data, ({1})->len)",
    Intrinsic.STRIP: "tt_str_strip({0}, NULL, TT_BOTH)",
    Intrinsic.LSTRIP: "tt_str_strip({0}, NULL, TT_LEFT)",
    Intrinsic.RSTRIP: "tt_str_strip({0}, NULL, TT_RIGHT)",
    Intrinsic.STRIP_CHARS: "tt_str_strip({0}, {1}, TT_BOTH)",
    Intrinsic.REMOVEPREFIX: "tt_str_removeprefix({0}, {1})",
    Intrinsic.REMOVESUFFIX: "tt_str_removesuffix({0}, {1})",
    Intrinsic.ZFILL: "tt_str_zfill({0}, {1}, {line})",
    **{Intrinsic(name): f"tt_str_{name}({{0}})" for name in STR_CASES},
    **{
        Intrinsic(f"{name}{suffix}"): f"tt_str_justify({{0}}, {{1}}, {fill}, '{how}', {{line}})"
        for name, how in (("ljust", "<"), ("rjust", ">"), ("center", "^"))
        for suffix, fill in (("", "{2}"), ("_space", '&(tt_str){{(char *)" ", 1, 1}}'))
    },
    Intrinsic.REPLACE: "tt_str_replace({0}, {1}, {2}, {line})",
    Intrinsic.REVERSE: "tt_reverse_{m}({0})",
    Intrinsic.SORT: "tt_sort_{m}({0}, {1}, {line})",
    **{Intrinsic(name): f"tt_str_{name}({{0}})" for name in STR_PREDICATES},
    Intrinsic.POW_MOD: "tt_pow_mod({0}, {1}, {2}, {line})",
    Intrinsic.LSTRIP_CHARS: "tt_str_strip({0}, {1}, TT_LEFT)",
    Intrinsic.RSTRIP_CHARS: "tt_str_strip({0}, {1}, TT_RIGHT)",
    Intrinsic.CONCAT: "tt_concat_{m}({0}, {1})",
    Intrinsic.RANGE_LEN: "tt_range_len({0}, {1}, {2})",
    Intrinsic.RANGE_AT: "tt_range_at({0}, {1}, {2})",
    Intrinsic.STR_PUSH: "tt_str_push({0}, {1})",
    Intrinsic.ENUM_NAME: "tt_ename_{m}({0})",
    Intrinsic.CLASS_NAME: "tt_class_name((const tt_vt *)({0})->vt)",
    Intrinsic.ENUM_VALUE: "tt_evalue_{m}({0})",
    Intrinsic.DICT_SET: "tt_set_{m}({0}, {1}, {2})",
    Intrinsic.DICT_INDEX: "tt_index_{key}({0}, {1}, {line})",
    Intrinsic.SETDEFAULT: "tt_enter_{m}({0}, {1}, {2})",
    Intrinsic.NTH: "tt_nth_{m}({0}, {1})",
    Intrinsic.REPEAT: "tt_repeat_{m}({0}, {1}, {line})",
    Intrinsic.ANY: "({0})",
    Intrinsic.ALL: "({0})",
    Intrinsic.ANY_OF: "tt_any_{m}({0})",
    Intrinsic.ALL_OF: "tt_all_{m}({0})",
    Intrinsic.MAX_OF: "tt_max_{m}({0}, {line})",
    Intrinsic.MIN_OF: "tt_min_{m}({0}, {line})",
    Intrinsic.MAX_OR: "tt_max_or_{m}({0}, {1})",
    Intrinsic.MIN_OR: "tt_min_or_{m}({0}, {1})",
    Intrinsic.MAX_AT: "tt_max_at_{m}({0}, {line})",
    Intrinsic.MIN_AT: "tt_min_at_{m}({0}, {line})",
    Intrinsic.STR_INDEX: "tt_str_index({0}, {1}, {line})",
    Intrinsic.STR_SLICE: "tt_str_slice({0}, {1}, {2})",
    Intrinsic.LIST_SLICE: "tt_slice_{m}({0}, {1}, {2})",
    Intrinsic.LIST_VIEW: "tt_view_{m}({0}, {1}, {2})",
    Intrinsic.LIST_VIEW_TAKE: "tt_view_take_{m}({0}, {1}, {2})",
    Intrinsic.ENTRIES_VIEW: "tt_entries_{m}({0})",
    Intrinsic.LIST_SLICE_OUT: "tt_slice_out_{m}({0}, {1}, {2}, {3}, {4}, {line})",
    Intrinsic.LIST_KEEP: "tt_keep_{m}({0}, ({1})->data, ({1})->len)",
    Intrinsic.LIST_SLICE_TAKE: "tt_slice_take_{m}({0}, {1}, {2}, {3}, {4}, {line})",
    Intrinsic.STR_STEP: "tt_str_step({0}, {1}, {2}, {3}, {4}, {line})",
    Intrinsic.LIST_STEP: "tt_step_{m}({0}, {1}, {2}, {3}, {4}, {line})",
    Intrinsic.STR_NEXT: "tt_str_next({0}, {1})",
    Intrinsic.STR_LAST: "tt_str_last({0}, {1})",
    Intrinsic.NEXT: "tt_resume_{m}({0}, false)",
    Intrinsic.DELEGATED: "tt_resume_{m}({0}, given)",
    Intrinsic.YIELDED: "(({0})->state > 0)",
    Intrinsic.RETURNED: "(({0})->state = -1, ({0})->_0)",
    Intrinsic.FINISHED: "(({0})->state == -2)",
    Intrinsic.LIST_SWAP: "tt_swap_{m}({0}, {1}, {2})",
    Intrinsic.ENCODE: "tt_str_encode({0}, {1}, {2}, {line})",
    Intrinsic.DECODE: "tt_bytes_decode({0}, {1}, {2}, {line})",
    Intrinsic.ENCODE_CODED: "tt_coded_encode({0}, {1}, {2}, {line})",
    Intrinsic.DECODE_CODED: "tt_coded_decode({0}, {1}, {2}, {line})",
    Intrinsic.OPEN_CODED: "tt_file_coded(tt_file_open({0}, (char){2}, {line}), {1}, {3})",
    Intrinsic.ENCODE_NAMED: "tt_str_encode_named({0}, {1}, {2}, {line})",
    Intrinsic.DECODE_NAMED: "tt_bytes_decode_named({0}, {1}, {2}, {line})",
    Intrinsic.BYTES_HEX: "tt_bytes_hex({0})",
    Intrinsic.FROMHEX: "tt_bytes_fromhex({0}, {line})",
    Intrinsic.THROW: "(tt_reraise({1}), (void)tt_resume_{m}({0}, true), tt_throw_passed({1}), "
    'tt_exit_ignored("generator didn\'t stop after throw()"))',
    Intrinsic.OPEN_READ: "tt_file_open({0}, 'r', {line})",
    Intrinsic.OPEN_DECODING: "tt_file_open_decoding({0}, (char){1}, {2}, {line})",
    Intrinsic.OPEN_ENCODED: "tt_file_open_encoded({0}, {1}, {2}, {3}, {line})",
    Intrinsic.OPEN_DESCRIPTOR: "tt_file_open_fd({0}, (char){1}, {2}, {line})",
    Intrinsic.OPEN_WRITE: "tt_file_open({0}, 'w', {line})",
    Intrinsic.OPEN_APPEND: "tt_file_open({0}, 'a', {line})",
    Intrinsic.OPEN_CREATE: "tt_file_open({0}, 'x', {line})",
    Intrinsic.OPEN_READ_BYTES: "tt_bfile_open({0}, 'r', {line})",
    Intrinsic.OPEN_WRITE_BYTES: "tt_bfile_open({0}, 'w', {line})",
    Intrinsic.OPEN_APPEND_BYTES: "tt_bfile_open({0}, 'a', {line})",
    Intrinsic.OPEN_CREATE_BYTES: "tt_bfile_open({0}, 'x', {line})",
    Intrinsic.OPEN_UPDATE_BYTES: "tt_bfile_open({0}, (char){1}, {line})",
    Intrinsic.INPUT: "tt_input({0}, {line})",
    Intrinsic.STD_STREAM: "tt_std_stream({0})",
    Intrinsic.FILE_READ: "tt_file_read({0}, {line})",
    Intrinsic.FILE_READLINE: "tt_file_readline({0}, {line})",
    Intrinsic.FILE_READLINES: "tt_file_readlines({0}, {line})",
    Intrinsic.FILE_READLINES_BYTES: "tt_file_readlines_bytes({0}, {line})",
    Intrinsic.FILE_READ_SOME: "tt_file_read_some({0}, {1}, {line})",
    Intrinsic.FILE_READLINE_SOME: "tt_file_readline_some({0}, {1}, {line})",
    Intrinsic.FILE_FILENO: "tt_file_descriptor({0}, {line})",
    Intrinsic.FILE_ISATTY: "tt_file_terminal({0}, {line})",
    Intrinsic.FILE_READABLE: "tt_file_reads({0}, {line})",
    Intrinsic.FILE_WRITABLE: "tt_file_writes({0}, {line})",
    Intrinsic.FILE_SEEKABLE: "tt_file_seeks({0}, {line})",
    Intrinsic.FILE_NAME: "tt_file_name({0})",
    Intrinsic.FILE_WRITE: "tt_file_write({0}, {1}, {line})",
    Intrinsic.FILE_CLOSE: "tt_file_close({0}, {line})",
    Intrinsic.FILE_FLUSH: "tt_file_flush({0}, {line})",
    Intrinsic.FILE_ENTER: "tt_file_enter({0}, {line})",
    Intrinsic.FILE_NEXTLINE: "tt_file_nextline({0}, {line})",
    Intrinsic.FILE_TELL: "tt_file_tell({0}, {line})",
    Intrinsic.FILE_SEEK: "tt_file_seek({0}, {1}, 0, {line})",
    Intrinsic.FILE_SEEK_FROM: "tt_file_seek({0}, {1}, {2}, {line})",
    Intrinsic.FILE_TRUNCATE: "tt_file_truncate({0}, true, 0, {line})",
    Intrinsic.FILE_TRUNCATE_TO: "tt_file_truncate({0}, false, {1}, {line})",
}
OPENS_PATH = frozenset(
    {
        *(Intrinsic.OPEN_READ, Intrinsic.OPEN_DECODING, Intrinsic.OPEN_ENCODED),
        *(Intrinsic.OPEN_CODED, Intrinsic.OPEN_WRITE, Intrinsic.OPEN_APPEND, Intrinsic.OPEN_CREATE),
        *(Intrinsic.OPEN_READ_BYTES, Intrinsic.OPEN_WRITE_BYTES, Intrinsic.OPEN_APPEND_BYTES),
        *(Intrinsic.OPEN_CREATE_BYTES, Intrinsic.OPEN_UPDATE_BYTES),
    }
)
MAY_WAIT = OPENS_PATH | {
    *(Intrinsic.OPEN_DESCRIPTOR, Intrinsic.INPUT, Intrinsic.FILE_READ, Intrinsic.FILE_READLINE),
    *(Intrinsic.FILE_READLINES, Intrinsic.FILE_READLINES_BYTES, Intrinsic.FILE_READ_SOME),
    *(Intrinsic.FILE_READLINE_SOME, Intrinsic.FILE_WRITE, Intrinsic.FILE_CLOSE, Intrinsic.FILE_FLUSH),
    *(Intrinsic.FILE_NEXTLINE, Intrinsic.FILE_TELL, Intrinsic.FILE_SEEK, Intrinsic.FILE_SEEK_FROM),
    *(Intrinsic.FILE_TRUNCATE, Intrinsic.FILE_TRUNCATE_TO),
}
TEXT_OR_BYTES = (
    *(Intrinsic(name) for name in ("join", "strip", "lstrip", "rstrip")),
    *(Intrinsic(f"{name}_chars") for name in ("strip", "lstrip", "rstrip")),
    *(Intrinsic(name) for name in ("upper", "lower", "replace", "str_index", "str_slice", "str_step", "str_next")),
    *(Intrinsic(name) for name in ("partition", "rpartition", "zfill")),
    *(Intrinsic(f"{name}{suffix}") for name in ("ljust", "rjust", "center") for suffix in ("", "_space")),
)


def held_or_null(t: Type, arg: str) -> str:
    return f"({arg}->has ? tt_val_{mangle(t)}({arg}) : NULL)" if isinstance(t, OptT) else arg


def by_receiver(template: str, types: list[Type], args: list[str], line: int) -> str:
    given = list(map(held_or_null, types, args))
    return rendered(template.replace("tt_str_", "tt_bytes_") if types[0] == BYTES else template, types, given, line)


def raising_name(t: Type) -> str:
    key = t.key if isinstance(t, DictT) else t.elem if isinstance(t, SetT) else NONE
    return printed_name(t) if shown_apart(key) else mangle(t)


def rendered(render: "Render", types: list[Type], args: list[str], line: int) -> str:
    if isinstance(render, str):
        return render.format(*args, m=mangle(types[0]), key=raising_name(types[0]), line=line)
    return render(types, args, line)


def convert(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    if shown(intrinsic, types[0]):
        return f"tt_{intrinsic.value}_of_{printed_name(types[0])}({args[0]})"
    found = conversion(intrinsic, *types)
    assert found is not None
    if isinstance(found.c, FormatField):
        return format_value(found.c, types[0], args[0], line)
    return filled(found.c.replace("{held}", mangle(types[0])), found.result, args, line)


def filled(c: str, result: Type, args: list[str], line: int) -> str:
    return c.format(*args, line=line, result=ctype(result), name=mangle(result))


ORDER = {"Lt": "TT_LT", "LtE": "TT_LE", "Gt": "TT_GT", "GtE": "TT_GE"}


def format_value(f: FormatField, t: Type, arg: str, line: int) -> str:
    spec, kind = f.spec, f.kind
    if spec is None:
        return convert(Intrinsic.STR, [t], [arg], line)
    ty = f"'{spec.type}'" if spec.type else "0"
    sep = f"'{spec.group}'" if spec.group else "0"
    alt = "true" if spec.alt else "false"
    if kind == "str":
        body = f"tt_fmt_cut({convert(Intrinsic.STR, [t], [arg], line)}, {spec.prec})"
    elif isinstance(t, OpaqueT) and t.rules.shown is not None:
        zeros = spec.width if spec.zeros else 0
        text = t.rules.shown.format(arg, type=ty, prec=spec.prec, sign=spec.sign, alt=alt, zeros=zeros, line=line)
        body = f"tt_fmt_group({text}, {sep}, 3)"
    elif kind == "int" and spec.type not in FLOAT_TYPES:
        body = f"tt_fmt_int({arg}, {ty}, '{spec.sign}', {alt}, {sep}, {line})"
    else:
        body = f"tt_fmt_float((double)({arg}), {ty}, {spec.prec}, '{spec.sign}', {alt}, {sep})"
    if spec.width == 0:
        return body
    fill, size = c_string(spec.fill)
    return f"tt_fmt_pad({body}, {fill}, {size}, '{spec.align}', {spec.width}, {line})"


def str_build(types: list[Type], args: list[str], line: int) -> str:
    return f"tt_str_build((tt_str *[]){{{', '.join(args)}}}, {len(args)})"


def sum_of(types: list[Type], args: list[str], line: int) -> str:
    return f"tt_sum_{mangle(types[0])}({args[0]}, {args[1] if len(args) > 1 else '0'}, {line})"


def sum_step(types: list[Type], args: list[str], line: int) -> str:
    if summed(types[1]):
        return f"tt_sum_step_{mangle(types[1])}({args[0]}, {args[1]}, {line})"
    if types[1] == INT:
        return f"tt_isum_add({args[0]}, {args[1]}, {line})"
    return f"tt_fsum_add(&({args[0]})->f0, &({args[0]})->f1, {args[1]})"


def sorted_of(types: list[Type], args: list[str], line: int) -> str:
    t = types[0]
    return f"tt_sorted_{mangle(t)}({args[0]}, {args[1]}, {line})"


def keyed_of(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    keys, items = mangle(types[0]), mangle(types[1])
    if intrinsic in (Intrinsic.MIN_BY, Intrinsic.MAX_BY):
        return f"tt_take_{items}({args[1]}, tt_{intrinsic.value[:3]}_at_{keys}({args[0]}, {line}), {line})"
    rank = f"tt_rank_{keys}({args[0]}, {args[2]}, {line})"
    return f"tt_permute{'d' if intrinsic is Intrinsic.SORTED_BY else ''}_{items}({args[1]}, {rank})"


RANGED: dict[Intrinsic, str] = {
    Intrinsic.FIND: "tt_str_locate({0}, {1}, {start}, {end}, false)",
    Intrinsic.RFIND: "tt_str_locate({0}, {1}, {start}, {end}, true)",
    Intrinsic.INDEX: "tt_str_found(tt_str_locate({0}, {1}, {start}, {end}, false), {line})",
    Intrinsic.RINDEX: "tt_str_found(tt_str_locate({0}, {1}, {start}, {end}, true), {line})",
    Intrinsic.COUNT: "tt_str_count_in({0}, {1}, {start}, {end})",
    Intrinsic.STARTSWITH: "tt_str_affixed({0}, {items}, {start}, {end}, false)",
    Intrinsic.ENDSWITH: "tt_str_affixed({0}, {items}, {start}, {end}, true)",
}


def ranged_of(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    call = RANGED[intrinsic].replace("tt_str_found", "tt_bytes_found") if types[0] == BYTES else RANGED[intrinsic]
    start = args[2] if len(args) > 2 else "0"
    end = args[3] if len(args) > 3 else "INT64_MAX"
    items = f"({args[1]})->data, ({args[1]})->len" if isinstance(types[1], VarTupleT) else f"{args[1]}, 1"
    return call.format(*args, items=items, start=start, end=end, line=line)


def expandtabs_of(types: list[Type], args: list[str], line: int) -> str:
    if len(args) == 1:
        return f"tt_str_expandtabs({args[0]}, 8, {line})"
    beyond = beyond_limit(args[1], C_INT, line)
    return f"({beyond} ? tt_no_str() : tt_str_expandtabs({args[0]}, (int)({args[1]}), {line}))"


def splitlines_of(types: list[Type], args: list[str], line: int) -> str:
    return f"{text_prefix(types)}splitlines({args[0]}, {args[1] if len(args) > 1 else 'false'})"


def text_prefix(types: list[Type]) -> str:
    return "tt_bytes_" if types[0] == BYTES else "tt_str_"


def translate_of(types: list[Type], args: list[str], line: int) -> str:
    return f"tt_str_translate({args[0]}, {args[1]}, {args[2]}, {args[3] if len(args) > 3 else 'NULL'}, {line})"


def split_of(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    sep = held_or_null(types[1], args[1]) if len(types) > 1 and types[1] != INT else "NULL"
    limit = args[-1] if types[-1] == INT and len(types) > 1 else "-1"
    return f"{text_prefix(types)}{intrinsic.value}({args[0]}, {sep}, {limit}, {line})"


def dict_keys(d: str) -> str:
    return f"&({d})->keys, ({d})->gone.len ? ({d})->gone.data : NULL, ({d})->used"


def set_of(types: list[Type], args: list[str], line: int) -> str:
    t = types[0]
    if isinstance(t, SetT):
        return f"tt_merged_{mangle(t)}({args[0]})"
    if isinstance(t, ListT):
        return f"tt_sfrom_list_{mangle(SetT(t.elem))}({args[0]})"
    if isinstance(t, DictT):
        return f"tt_poured_{mangle(SetT(t.key))}({dict_keys(args[0])})"
    return f"tt_sfrom_text_{mangle(SetT(STR))}({args[0]})"


def set_operation(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    m = mangle(types[0])

    def call(name: str, i: int, first: str) -> str:
        if isinstance(types[i], DictT):
            return f"tt_{name}_{m}_D({first}, {dict_keys(args[i])})"
        listed = "_L" if isinstance(types[i], ListT) else ""
        return f"tt_{name}_{m}{listed}({first}, {args[i]})"

    if intrinsic not in SET_CHAINS:
        return f"({', '.join(call(intrinsic.value, i, args[0]) for i in range(1, len(args)))})"
    out = call(intrinsic.value, 1, args[0])
    for i in range(2, len(args)):
        out = call(f"{intrinsic.value}_more", i, f"{out}, {args[0]}")
    return out


KEY_CHANGES = {
    Intrinsic.KEYS_OR: ("tt_keys_or_{m}({0}, {1})", "tt_keys_or_view_{m}({0}, {1})"),
    Intrinsic.KEYS_SUB: ("tt_keys_sub_{m}({0}, {1})", "tt_keys_sub_view_{m}({0}, {1})"),
    Intrinsic.KEYS_XOR: ("tt_keys_xor_{m}({0}, {1})", "tt_keys_xor_view_{m}({0}, {1})"),
}


def keyed_set(t: Type) -> str:
    assert isinstance(t, SetT | DictT)
    return mangle(SetT(t.key if isinstance(t, DictT) else t.elem))


def key_change(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    left, right = types
    m = keyed_set(left)
    held = f"tt_poured_{m}({dict_keys(args[0])})" if isinstance(left, DictT) else f"tt_merged_{m}({args[0]})"
    of_set, of_view = KEY_CHANGES[intrinsic]
    if isinstance(right, DictT):
        return of_view.format(held, dict_keys(args[1]), m=m)
    return of_set.format(held, args[1], m=m)


def keys_in_both(types: list[Type], args: list[str], line: int) -> str:
    m = keyed_set(types[0])
    if all(isinstance(t, DictT) for t in types):
        return f"tt_keys_and_view_{m}({dict_keys(args[0])}, {dict_keys(args[1])})"
    view, held = args if isinstance(types[0], DictT) else args[::-1]
    frozen = "true" if any(isinstance(t, FrozenSetT) for t in types) else "false"
    return f"tt_keys_and_{m}({dict_keys(view)}, {held}, {frozen})"


def tuple_fields(t: Type, arg: str) -> list[tuple[Type, str]]:
    access = f"({arg})." if is_copy(t) else f"({arg})->"
    return [(e, f"{access}f{i}") for i, e in enumerate(parts_of(t))]


def tuple_concat(types: list[Type], args: list[str], line: int) -> str:
    fields: list[str] = []
    for t, arg in zip(types, args, strict=True):
        fields += [duplicate(e, x) for e, x in tuple_fields(t, arg)]
    joined = TupleT(tuple(e for t in types if isinstance(t, TupleT) for e in t.elems))
    return f"(({ctype(joined)}){{{', '.join(fields)}}})"


def value_test(op: str, t: Type, args: list[str]) -> str:
    a, b = (f"&({x})" if is_copy(t) else x for x in args)
    if op in ORDER:
        return f"tt_cmp_{mangle(t)}({a}, {b}, {ORDER[op]})"
    test = f"tt_eq_{mangle(t)}({a}, {b})"
    return test if op == "Eq" else f"(!{test})"


def same_item(t: Type, item: str, x: str, item_type: Type) -> str:
    if t != item_type:
        return f"(tt_cmp_if({x}, {item}) == 0)" if t == INT else f"(tt_cmp_fi({x}, {item}) == 0)"
    if isinstance(t, TupleT | OpaqueT):
        return value_test("Eq", t, [item, x if is_copy(t) else f"&{x}"])
    return f"({item} == {x})" if is_copy(t) else f"tt_str_eq({item}, &{x})"


def length(types: list[Type], args: list[str], line: int) -> str:
    t, arg = types[0], args[0]
    if isinstance(t, TupleT):
        return constant(len(t.elems))
    if isinstance(t, DictT | SetT):
        return f"({arg})->used"
    return f"tt_str_len({arg})" if t == STR else f"({arg})->len"


def counted(types: list[Type], args: list[str], line: int) -> str:
    if isinstance(types[0], TupleT):
        return "true"
    sized = "false" if types[0] == STR or isinstance(types[0], SetT) else args[2] if len(args) > 2 else "true"
    return f"tt_counted({length(types, args, line)}, {args[1]}, {sized}, {line})"


def copied(types: list[Type], args: list[str], line: int) -> str:
    return args[0] if is_copy(types[0]) else f"tt_copy_{mangle(types[0])}({args[0]})"


def present_truth(t: OptT, arg: str) -> str:
    inner = t.inner
    if is_copy(t):
        has, value = f"({arg}).has", f"({arg}).val"
    else:
        held = f"tt_val_{mangle(t)}({arg})"
        has, value = f"({arg})->has", f"*{held}" if is_copy(inner) else held
    if not may_be_empty(inner):
        return f"({has})"
    return f"({has} && {nonempty([inner], [value], 0)})"


def member_truth(t: UnionT, arg: str) -> str:
    held = f"({arg})" + ("." if is_copy(t) else "->")
    places = [f"{'' if is_copy(m) else '&'}{held}m{i}[0]" for i, m in enumerate(t.members)]
    tests = [nonempty([m], [p], 0) if may_be_empty(m) else "true" for m, p in zip(t.members, places, strict=True)]
    chosen = [f"{held}tag == {i} ? {test} : " for i, test in enumerate(tests[:-1])]
    return f"({''.join(chosen)}{tests[-1]})"


def nonempty(types: list[Type], args: list[str], line: int) -> str:
    t, arg = types[0], args[0]
    if t in NUMBERS or t == BOOL:
        return f"(({arg}) != 0)"
    if zero_is_false(t):
        return f"tt_truth_{mangle(t)}({arg})"
    if isinstance(t, OptT | UnionT):
        return present_truth(t, arg) if isinstance(t, OptT) else member_truth(t, arg)
    if isinstance(t, TupleT):
        return constant(bool(t.elems))
    if isinstance(t, DictT | SetT):
        return f"({length(types, args, line)} > 0)"
    return f"(({arg})->len > 0)"


def called_value(types: list[Type], args: list[str], line: int) -> str:
    if isinstance(types[0], BoxFnT):
        return f"(*{args[0]})->head.call({', '.join([f'&(*{args[0]})->head', *args[1:]])})"
    return f"{args[0]}->call({', '.join(args)})"


Render = str | Callable[[list[Type], list[str], int], str]


INTRINSICS: dict[Intrinsic, Render] = {
    **TEMPLATES,
    **{i: partial(by_receiver, TEMPLATES[i]) for i in TEXT_OR_BYTES},
    **ASYNC_INTRINSICS,
    **{intrinsic: partial(convert, intrinsic) for intrinsic, *_ in CONVERSIONS},
    Intrinsic.LEN: length,
    Intrinsic.COUNTED: counted,
    Intrinsic.NONEMPTY: nonempty,
    Intrinsic.COPY: copied,
    Intrinsic.VALUE_EQ: lambda types, args, line: value_test("Eq", types[0], args),
    Intrinsic.VALUE_LT: lambda types, args, line: value_test("Lt", types[0], args),
    Intrinsic.VALUE_LE: lambda types, args, line: value_test("LtE", types[0], args),
    Intrinsic.VALUE_GT: lambda types, args, line: value_test("Gt", types[0], args),
    Intrinsic.VALUE_GE: lambda types, args, line: value_test("GtE", types[0], args),
    Intrinsic.TUPLE_CONCAT: tuple_concat,
    Intrinsic.SUM: sum_of,
    Intrinsic.STR_BUILD: str_build,
    Intrinsic.SORTED: sorted_of,
    Intrinsic.SUM_STEP: sum_step,
    Intrinsic.SET_OF: set_of,
    Intrinsic.KEY_SET: set_of,
    Intrinsic.KEYS_AND: keys_in_both,
    **{i: partial(key_change, i) for i in KEY_CHANGES},
    Intrinsic.TUPLE_OF: lambda types, args, line: f"tt_fit_{mangle(types[0])}({args[0]})",
    Intrinsic.CALL: called_value,
    **{i: partial(split_of, i) for i in (Intrinsic.SPLIT, Intrinsic.RSPLIT)},
    **{i: partial(ranged_of, i) for i in RANGED},
    Intrinsic.EXPANDTABS: expandtabs_of,
    Intrinsic.SPLITLINES: splitlines_of,
    Intrinsic.TRANSLATE: translate_of,
    **{i: partial(set_operation, i) for i in SET_METHODS.values()},
    **{i: partial(keyed_of, i) for i in (Intrinsic.SORT_BY, Intrinsic.SORTED_BY, Intrinsic.MIN_BY, Intrinsic.MAX_BY)},
    **EXCEPTION_RENDERS,
}
