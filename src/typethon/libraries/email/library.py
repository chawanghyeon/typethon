import ast
import re
from email import _header_value_parser, _policybase, contentmanager, errors
from importlib.resources import files
from inspect import getsource

from typethon.libraries.datetime.type import DATETIME
from typethon.libraries.email.forms import MAKERS, NO_DATE, UTILS, EmailForms
from typethon.libraries.socket.library import LIBRARY as SOCKET
from typethon.middle.library import (
    DEFINITIONS_FILE,
    CallCheck,
    Key,
    Library,
    Phase,
    Picked,
    Refusal,
    Site,
    Stage,
    Variant,
    internal_name,
)
from typethon.middle.types import BYTES, INT, Mode, Type
from typethon.syntax.import_forms import whole_imports

HOME = "email.message"
PACKAGES = ("email", "email.mime")
SHARED = f"email/{DEFINITIONS_FILE}"
FOLDERS = ("email/coding", "email/addresses", "email/folding", "email/bodies", "email")
ENCODERS, ERRORS = "email.encoders", "email.errors"
MIME = {
    "email.mime.application": "MIMEApplication",
    "email.mime.base": "MIMEBase",
    "email.mime.multipart": "MIMEMultipart",
    "email.mime.text": "MIMEText",
}
PROVIDED = {
    HOME: ("EmailMessage", "Message"),
    "email.header": ("Header",),
    ENCODERS: ("encode_7or8bit", "encode_base64", "encode_noop"),
    ERRORS: (
        "HeaderParseError",
        "HeaderWriteError",
        "MessageError",
        "MessageParseError",
        "MultipartConversionError",
    ),
    UTILS: (
        "format_datetime",
        "formataddr",
        "formatdate",
        "getaddresses",
        "make_msgid",
        "mktime_tz",
        "parseaddr",
        "parsedate",
        "parsedate_to_datetime",
        "parsedate_tz",
        "quote",
        "unquote",
    ),
    **{module: (name,) for module, name in MIME.items()},
}
HOMES = {name: module for module, names in PROVIDED.items() for name in names}
MODULES = ("email", *PROVIDED)
DEFINED = re.compile(r"(?m)^(?:def|class) (\w+)")
PARSER = getsource(_header_value_parser)
HOST: dict[str, int | str] = {
    **SOCKET.host,
    "CHECKS_LINES": int(hasattr(errors, "HeaderWriteError")),
    "CHECKS_NAMES": int(hasattr(_policybase, "validate_header_name")),
    "FOLDING": 2 if "last_word_is_ew" in PARSER else int("leading_whitespace" in PARSER),
    "LOWERS_CHARSET": int("output_charset" in getsource(contentmanager)),
}
READING = Refusal("typethon writes messages and does not read one from its text", "read the parts of it you need")
POLICY = Refusal(
    "a message is written with the policy that is the default of its class",
    "use `EmailMessage()` or the `email.mime` classes",
)
DECODING = Refusal("typethon has no reader of encoded headers", "keep the text that you gave to the header")
REFUSED = {
    **dict.fromkeys(("email.message_from_binary_file", "email.message_from_bytes", "email.message_from_file"), READING),
    **dict.fromkeys(("email.message_from_string", "email.parser", "email.iterators"), READING),
    **dict.fromkeys(("email.policy", "email.generator", "email.contentmanager"), POLICY),
    "email.charset": Refusal("typethon has no `email.charset`", 'write the name of the charset, as `"utf-8"`'),
    "email.headerregistry": Refusal("typethon has no `email.headerregistry`", "write `formataddr((name, address))`"),
    "email.header.decode_header": DECODING,
    "email.header.make_header": DECODING,
    "email.message.MIMEPart": Refusal("typethon has no `email.message.MIMEPart`", "use `EmailMessage`"),
    f"{ENCODERS}.encode_quopri": Refusal(
        "typethon has no `encode_quopri`", 'write `set_content(text, cte="quoted-printable")` of an `EmailMessage`'
    ),
    f"{UTILS}.localtime": Refusal(
        "typethon has no `email.utils.localtime`", "write `datetime.now().astimezone()` of `datetime`"
    ),
}
MESSAGE = internal_name(HOME, "Message")
DATA_CALLS = ("set_content", "add_alternative", "add_attachment", "add_related")
VARIANTS = {
    f"{MESSAGE}.get": (Variant(f"{MESSAGE}.get__text", 1, "failobj", Picked.TEXT),),
    f"{MESSAGE}.get_all": (Variant(f"{MESSAGE}.get_all__list", 1, "failobj"),),
    f"{MESSAGE}.get_payload": (
        Variant(f"{MESSAGE}.get_payload__part", 0, "i", Picked.TYPE, (INT,)),
        Variant(f"{MESSAGE}.get_payload__decoded", 1, "decode", Picked.GIVEN),
    ),
    **{
        f"{MESSAGE}.{name}": (Variant(f"{MESSAGE}.{name}__data", 0, "string", Picked.TYPE, (BYTES,)),)
        for name in DATA_CALLS
    },
}


def native(name: str, count: int, result: Type, c: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        site.args(e, [(INT, Mode.READ)] * count, name)
        site.template(e, c)
        return result

    return check


ZONE = "tt_dt_timezone(tt_dt_timedelta(0, {0}, 0, 0, 0, 0, 0, {line}), {line}).f0"
MOMENT = "tt_dt_datetime({0}, {1}, {2}, {3}, {4}, {5}, 0, {6}, {7}, 0, {line})"
FUNCTIONS = {
    "$native_email_zone": native("$native_email_zone", 1, INT, ZONE),
    "$native_email_datetime": native("$native_email_datetime", 8, DATETIME, MOMENT),
    NO_DATE: native(NO_DATE, 0, DATETIME, "tt_dt_nodatetime()"),
}


def defined_names(*folders: str) -> list[str]:
    folder = files("typethon").joinpath("libraries")
    return [name for path in folders for name in DEFINED.findall(folder.joinpath(path, DEFINITIONS_FILE).read_text())]


SAME: dict[str, Key] = {
    **{name: (HOME, "Message" if name in MAKERS else name) for name in defined_names(*FOLDERS)},
    **{name: (SOCKET.name, name) for name in defined_names(SOCKET.name)},
}


def library_of(module: str) -> Library:
    makers = {name: made for name, made in MAKERS.items() if HOMES[name] == module}
    first = module == HOME
    return Library(
        module,
        functions=FUNCTIONS if first else {},
        sources={module: SHARED},
        host=HOST,
        same_as=SAME,
        overloads={name: ((made, lambda call: True),) for name, made in makers.items()},
        variants=VARIANTS if first else {},
        imported_from={name: home for name, home in HOMES.items() if home != module},
        refused={name: refusal for name, refusal in REFUSED.items() if name.rpartition(".")[0] == module},
        forms=EmailForms,
        stages=(Stage(Phase.WRITTEN, lambda tree, given: whole_imports(tree, PACKAGES, MODULES)),) if first else (),
    )


LIBRARIES = tuple(library_of(module) for module in MODULES)
