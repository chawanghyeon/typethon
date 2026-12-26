from typethon.codegen.c_names import c_function, printed_name
from typethon.codegen.shown import captured, repr_item, str_item
from typethon.libraries.json.any_values import value_tree
from typethon.libraries.json.trees import TREE, Trees, text_tree
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import STR, ClassT, EnumT, NamedT, NewT, OpaqueT, Type

NOTHING = f"{TREE} made = {{0}};"
ZONED = f"if (tt_tree_zoned(&parts[TT_KEPT_REPR])) {{ tt_drop_JsonTree(&made); made = ({TREE}){{0}}; }}"


def class_text(t: Type) -> str:
    return t.twin.text_class if isinstance(t, NewT) and t.twin is not None else ""


class FieldTrees(Trees):
    prefix = "tt_dict_from"
    options = "tt_json_keep = true; tt_json_in_model = true;"

    def name(self, t: Type) -> str:
        return f"{self.prefix}_{printed_name(t)}"

    def body(self, t: Type) -> str:
        if isinstance(t, EnumT | OpaqueT | NamedT) or class_text(t):
            return self.kept(t)
        return super().body(t)

    def held(self, t: Type) -> str:
        if not isinstance(t, ClassT) or self.prog.classes[t.name].typed:
            return super().held(t)
        fields = self.prog.classes[t.name].fields
        each = " ".join(self.entered(name, held) for name, held in fields.items())
        return f"{TREE} made = tt_any_room(TT_JSON_OBJECT, {len(fields)}); {each}"

    def kept(self, t: Type) -> str:
        traits = " | ".join(["0", *self.traits(t)])
        shown = text_tree(self.shown(t))
        return (
            f"(void)objects; {captured(repr_item(t, 'v'))} tt_str shown = tt_text_str(&text); "
            f"{TREE} parts[TT_KEPT_PARTS] = {{tt_any_text_of(&shown)}}; "
            f"{{ {self.own_text(t)} parts[TT_KEPT_STR] = tt_any_text_of(&own); tt_drop_str(&own); }} "
            f"{{ {self.json(t)} parts[TT_KEPT_JSON] = made; }} parts[TT_KEPT_NAME] = {shown}; "
            f"parts[TT_KEPT_TRAITS] = tt_any_int({traits}); parts[TT_KEPT_CLASS] = {text_tree(self.owner(t))}; "
            "tt_drop_str(&shown); return tt_any_listed(TT_JSON_KEPT, parts, TT_KEPT_PARTS);"
        )

    def shown(self, t: Type) -> str:
        return class_text(t) or self.prog.class_names.get(self.owner(t), self.owner(t))

    def owner(self, t: Type) -> str:
        return t.name if isinstance(t, EnumT | OpaqueT | NamedT) else class_text(t)

    def own_text(self, t: Type) -> str:
        if isinstance(t, EnumT) and self.prog.enums[t.name].tools.text:
            return f"tt_str own = {c_function(self.prog.enums[t.name].tools.text)}(*v);"
        return f"{captured(str_item(t, 'v'))} tt_str own = tt_text_str(&text);"

    def json(self, t: Type) -> str:
        if isinstance(t, EnumT):
            return self.member(t)
        if isinstance(t, NamedT):
            return self.tupled(t)
        if t == STR:
            return f"{TREE} made = tt_any_text_of(v);"
        if not isinstance(t, OpaqueT) or t.rules.json is None:
            return NOTHING
        return f"{self.whole(t)} {ZONED if t.rules.properties else ''}"

    def member(self, t: EnumT) -> str:
        enum = self.prog.enums[t.name]
        if enum.data:
            return NOTHING
        value = f"tt_evalue_{printed_name(t)}(*v)"
        if enum.value_type() != STR:
            return f"{TREE} made = tt_any_int({value});"
        return f"tt_str held = {value}; {TREE} made = tt_any_text_of(&held); tt_drop_str(&held);"

    def traits(self, t: Type) -> list[str]:
        if isinstance(t, NamedT):
            return ["TT_KEPT_WRITES"]
        if isinstance(t, EnumT):
            enum = self.prog.enums[t.name]
            writes = ["TT_KEPT_WRITES"] if enum.mixin or enum.prints_value else []
            return [] if enum.data else [*writes, *(["TT_KEPT_STANDS"] if enum.prints_value else [])]
        if not isinstance(t, OpaqueT):
            return []
        loose = ["TT_KEPT_LOOSE"] if t.rules.number or t.rules.properties else []
        return [*loose, *(["TT_KEPT_FALSY"] if t.rules.number or t.rules.falsy else [])]


def as_dict(call: DerivedCall) -> CText:
    return value_tree(call, FieldTrees(call.prog), "tt_dict_of")
