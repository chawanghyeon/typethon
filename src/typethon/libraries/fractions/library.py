from typethon.middle.library import Library, Picked, Variant, defined_in, internal_name
from typethon.middle.types import FLOAT, INT, ClassRules, NumberMethods, PythonTwin, Type

MODULE = "fractions"
FRACTION = internal_name(MODULE, "Fraction")
WITH_FLOAT = {
    "__add__": "add_float",
    "__radd__": "add_float",
    "__sub__": "sub_float",
    "__rsub__": "rsub_float",
    "__mul__": "mul_float",
    "__rmul__": "mul_float",
    "__truediv__": "div_float",
    "__rtruediv__": "rdiv_float",
    "__floordiv__": "floor_float",
    "__rfloordiv__": "rfloor_float",
    "__mod__": "mod_float",
    "__rmod__": "rmod_float",
    "__divmod__": "divmod_float",
    "__pow__": "pow_float",
}
COMPARED = {"__eq__": "equals", "__lt__": "less", "__le__": "most", "__gt__": "more", "__ge__": "least"}


def taking(method: str, t: Type, parameter: str = "other") -> Variant:
    return Variant(f"{FRACTION}.${method}", 0, parameter, Picked.TYPE, (t,))


VARIANTS = {
    **{f"{FRACTION}.{name}": (taking(method, FLOAT),) for name, method in WITH_FLOAT.items()},
    **{
        f"{FRACTION}.{name}": (taking(f"{method}_int", INT), taking(f"{method}_float", FLOAT))
        for name, method in COMPARED.items()
    },
    f"{FRACTION}.__round__": (taking("round_to", INT, "ndigits"),),
}
NUMBER = NumberMethods("$hash_value", "$plus", "$equals_int", "$equals_float")
TWIN = PythonTwin(MODULE, "Fraction", (("numerator", "$top", INT), ("denominator", "$bottom", INT)))

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    variants=VARIANTS,
    class_rules={FRACTION: ClassRules(handle=True, twin=TWIN, number=NUMBER)},
    pure=("Fraction",),
    offers=("Fraction.from_float",),
)
