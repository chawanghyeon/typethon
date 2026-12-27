import xml.etree.ElementTree as ET

from typethon.libraries.xml.forms import XmlForms, lower_elements, name_modules, wants_text
from typethon.libraries.xml.holders import MODULE
from typethon.middle.library import Library, Phase, Picked, Refusal, Stage, Variant, internal_name
from typethon.middle.types import BYTES, ClassRules, ClassT, Type

SHARED = "xml/definitions.py"
SAX = "xml.sax.saxutils"
ELEMENT, TREE = internal_name(MODULE, "Element"), internal_name(MODULE, "ElementTree")
ESCAPES = ("escape", "quoteattr", "unescape")


def leaves_out_comments() -> bool:
    return not list(ET.Comment("x").itertext())


def reads(text: str) -> bool:
    try:
        ET.fromstring(text)
    except ET.ParseError:
        return False
    return True


HOST = {
    "CHECKS_VERSION": int(not reads('<?xml version="2.0"?><a/>')),
    "TAGS_ONLY": int(leaves_out_comments()),
    "BLANKS": vars(ET).get("_XML_WHITESPACE", ""),
    "EMPTY_TAGS": " ".join(sorted(vars(ET)["HTML_EMPTY"])),
    "RAW_TAGS": " ".join(sorted(vars(ET).get("_CDATA_CONTENT_ELEMENTS", ("script", "style")))),
}
PROVIDED = (
    "PI",
    "XML",
    "Comment",
    "Element",
    "ElementTree",
    "ParseError",
    "ProcessingInstruction",
    "SubElement",
    "dump",
    "fromstring",
    "fromstringlist",
    "indent",
    "parse",
    "register_namespace",
    "tostring",
)
WHOLE = "typethon's ElementTree reads a whole document at once"
READ_WHOLE = "write `root = ET.parse(path).getroot()` and loop over `root.iter(tag)`"
NAMED = "write the name as a text, `{uri}name`"
REASONS = {
    **dict.fromkeys(("iterparse", "XMLParser", "XMLPullParser", "TreeBuilder"), Refusal(WHOLE, READ_WHOLE)),
    "QName": Refusal("typethon's ElementTree has names that are texts", NAMED),
    "XMLID": Refusal("two tables of one element would give it two owners", "write `root.find(\".//*[@id='x']\")`"),
    "tostringlist": Refusal("typethon's ElementTree writes one text", "write `ET.tostring(element)`"),
    "iselement": Refusal("a type tells whether a value is an element", "take a parameter of type `ET.Element`"),
    **dict.fromkeys(
        ("canonicalize", "C14NWriterTarget"),
        Refusal("typethon's ElementTree has no canonical form", "write `ET.tostring(element)`"),
    ),
}


def by_type(name: str, other: str, parameter: str, taken: Type) -> dict[str, tuple[Variant, ...]]:
    return {internal_name(MODULE, name): (Variant(internal_name(MODULE, other), 0, parameter, Picked.TYPE, (taken,)),)}


ELEMENT_TREE = Library(
    MODULE,
    sources={MODULE: SHARED},
    host=HOST,
    imported_from=dict.fromkeys(ESCAPES, SAX),
    refused={f"{MODULE}.{name}": refusal for name, refusal in REASONS.items()},
    overloads={"tostring": (("tostring__text", wants_text),)},
    variants={
        **by_type("fromstring", "fromstring__bytes", "text", BYTES),
        **by_type("XML", "XML__bytes", "text", BYTES),
        **by_type("parse__text", "parse__bytes", "text", BYTES),
        **by_type("dump", "dump__tree", "elem", ClassT(TREE)),
        **by_type("indent", "indent__tree", "tree", ClassT(TREE)),
        f"{ELEMENT}.get": (Variant(f"{ELEMENT}.$get_or", 1, "default"),),
        f"{ELEMENT}.findtext": (Variant(f"{ELEMENT}.$findtext_or", 1, "default"),),
        f"{TREE}.findtext": (Variant(f"{TREE}.$findtext_or", 1, "default"),),
    },
    class_rules={ELEMENT: ClassRules(renumbered="$number")},
    forms=XmlForms,
    stages=(
        Stage(Phase.WRITTEN, lambda tree, given: name_modules(tree)),
        Stage(Phase.NAMED, lower_elements),
    ),
)
SAXUTILS = Library(
    SAX,
    sources={SAX: SHARED},
    host=HOST,
    imported_from=dict.fromkeys(PROVIDED, MODULE),
    refused={
        f"{SAX}.{name}": Refusal(f"typethon has no `{SAX}.{name}`", "write the elements with `xml.etree.ElementTree`")
        for name in ("XMLFilterBase", "XMLGenerator", "prepare_input_source")
    },
)
