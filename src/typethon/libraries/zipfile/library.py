from typethon.libraries.zipfile.forms import ARCHIVE, MODULE, lower_archives
from typethon.middle.library import Library, Phase, Picked, Stage, Variant, defined_in, internal_name
from typethon.middle.types import ClassT

OPENED = internal_name(MODULE, ARCHIVE)
INFO = ClassT(internal_name(MODULE, "ZipInfo"))
WRITTEN_AT = {"writestr": "zinfo_or_arcname", "mkdir": "zinfo_or_directory_name"}
READ_AT = {"read": "name", "open": "name", "extract": "member"}
OLD_PAGE = bytes(range(128, 256)).decode("cp437")


def of_info(name: str, position: int, parameter: str) -> dict[str, tuple[Variant, ...]]:
    return {name: (Variant(f"{name}_info", position, parameter, Picked.TYPE, (INFO,)),)}


VARIANTS = {
    **of_info(f"{OPENED}__member", 1, "name"),
    **{k: v for name, at in {**READ_AT, **WRITTEN_AT}.items() for k, v in of_info(f"{OPENED}.{name}", 0, at).items()},
}
LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"OLD_PAGE": OLD_PAGE},
    same_as={
        "error": (MODULE, "BadZipFile"),
        "BadZipfile": (MODULE, "BadZipFile"),
        "zlib_error": ("zlib", "error"),
    },
    variants=VARIANTS,
    stages=(Stage(Phase.NAMED, lambda tree, given: lower_archives(tree, given.errors)),),
)
