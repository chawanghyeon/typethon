import os

from typethon.libraries.tarfile.forms import MODULE, lower_archives
from typethon.libraries.zipfile.forms import BUFFERS
from typethon.middle.library import Library, Phase, Picked, Refusal, Stage, Variant, defined_in, internal_name
from typethon.middle.types import ClassT

ARCHIVE = internal_name(MODULE, "TarFile")
INFO = ClassT(internal_name(MODULE, "TarInfo"))
SHARED = (*BUFFERS[:2], "byte_lines")
FILTERED = "a filter of `tarfile` is named by the text of `filter=`"
FILTER_ADVICE = 'write `extractall(path, filter="data")`, or `"tar"` or `"fully_trusted"`; `members=` takes a list'


def names_the_file() -> bool:
    try:
        os.path.realpath(f"{__file__}/x", strict=getattr(os.path, "ALLOW_MISSING", True))
    except NotADirectoryError as e:
        return bool(e.filename == os.path.realpath(__file__))
    return False


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"NAMES_FILE": int(names_the_file())},
    same_as={"struct_error": ("struct", "error"), **{name: ("io", name) for name in SHARED}},
    variants={
        f"{ARCHIVE}.addfile": (Variant(f"{ARCHIVE}.$addfile_from", 1, "fileobj", Picked.GIVEN),),
        **{
            f"{ARCHIVE}.{name}": (Variant(f"{ARCHIVE}.${name}_info", 0, "member", Picked.TYPE, (INFO,)),)
            for name in ("extract", "extractfile")
        },
    },
    refused={
        f"{MODULE}.{name}": Refusal(FILTERED, FILTER_ADVICE)
        for name in ("data_filter", "tar_filter", "fully_trusted_filter")
    },
    stages=(Stage(Phase.NAMED, lambda tree, given: lower_archives(tree, given.errors)),),
)
