from dataclasses import dataclass

from typethon.libraries.json.crossing import Constraints

OWNER = ", &r, got"


@dataclass(frozen=True)
class Stages:
    before: tuple[str, ...] = ()
    after: tuple[tuple[str | Constraints, int], ...] = ()


def staged(hooks: tuple[str, ...], body: str, at: str, objects: str, owner: str = OWNER) -> str:
    count = len(hooks)
    runs = " ".join(
        f"if (in[{k}]) in[{k + 1}] = {hook}(in[{k}], &held[{k}], e, {at}, &objects{owner});"
        for k, hook in enumerate(hooks)
    )
    freed = " ".join(f"tt_json_free(&held[{k}]);" for k in range(count))
    return (
        f"{{ tt_json *in[{count + 1}] = {{v}}; tt_json_doc held[{count}] = {{{{0}}}}; bool objects = {objects}; "
        f"{runs} v = in[{count}]; if (v) {{ {body} }} {freed} }}"
    )
