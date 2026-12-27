from typethon.libraries.zipfile.forms import ARCHIVE, MODULE, lower_archives
from typethon.middle.library import Library, Phase, Picked, Stage, Variant, defined_in, internal_name
from typethon.middle.types import ClassT

OPENED = internal_name(MODULE, ARCHIVE)
INFO = ClassT(internal_name(MODULE, "ZipInfo"))
WRITTEN_AT = {"writestr": "zinfo_or_arcname", "mkdir": "zinfo_or_directory_name"}
READ_AT = {"read": "name", "open": "name", "extract": "member"}
OLD_PAGE = bytes(range(128, 256)).decode("cp437")


def of_info(other: str, position: int, parameter: str) -> tuple[Variant, ...]:
    return (Variant(other, position, parameter, Picked.TYPE, (INFO,)),)


VARIANTS = {
    f"{OPENED}__member": of_info(f"{OPENED}__member_info", 1, "name"),
    **{f"{OPENED}.{name}": of_info(f"{OPENED}.${name}_info", 0, at) for name, at in {**READ_AT, **WRITTEN_AT}.items()},
}
LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"OLD_PAGE": OLD_PAGE},
    same_as={
        "error": (MODULE, "BadZipFile"),
        "BadZipfile": (MODULE, "BadZipFile"),
        "zlib_error": ("zlib", "error"),
        "struct_error": ("struct", "error"),
    },
    variants=VARIANTS,
    stages=(Stage(Phase.NAMED, lambda tree, given: lower_archives(tree, given.errors)),),
    offers=("ZipInfo.from_file",),
)
