from pydantic import BaseModel


class Wide(BaseModel):
    f0: int | None = None
    f1: int | None = None
    f2: int | None = None
    f3: int | None = None
    f4: int | None = None
    f5: int | None = None
    f6: int | None = None
    f7: int | None = None
    f8: int | None = None
    f9: int | None = None
    f10: int | None = None
    f11: int | None = None
    f12: int | None = None
    f13: int | None = None
    f14: int | None = None
    f15: int | None = None
    f16: int | None = None
    f17: int | None = None
    f18: int | None = None
    f19: int | None = None
    f20: int | None = None
    f21: int | None = None
    f22: int | None = None
    f23: int | None = None
    f24: int | None = None
    f25: int | None = None
    f26: int | None = None
    f27: int | None = None
    f28: int | None = None
    f29: int | None = None
    f30: int | None = None
    f31: int | None = None
    f32: int | None = None
    f33: int | None = None
    f34: int | None = None
    f35: int | None = None
    f36: int | None = None
    f37: int | None = None
    f38: int | None = None
    f39: int | None = None
    f40: int | None = None
    f41: int | None = None
    f42: int | None = None
    f43: int | None = None
    f44: int | None = None
    f45: int | None = None
    f46: int | None = None
    f47: int | None = None
    f48: int | None = None
    f49: int | None = None
    f50: int | None = None
    f51: int | None = None
    f52: int | None = None
    f53: int | None = None
    f54: int | None = None
    f55: int | None = None
    f56: int | None = None
    f57: int | None = None
    f58: int | None = None
    f59: int | None = None
    f60: int | None = None
    f61: int | None = None
    f62: int | None = None
    f63: int | None = None
    f64: int | None = None
    f65: int | None = None
    f66: int | None = None
    f67: int | None = None
    f68: int | None = None
    f69: int | None = None


class Wider(Wide):
    last: int = 0


def main() -> None:
    made = Wide(f0=1)
    print(made.model_dump(exclude_unset=True), made.model_fields_set)
    print(Wide(f62=1, f63=2, f64=3).model_dump_json(exclude_unset=True))
    read = Wide.model_validate_json('{"f1": 1, "f69": null}')
    print(read.model_dump_json(exclude_unset=True), sorted(read.model_fields_set))
    print(made.model_copy(update={"f65": 5}).model_dump_json(exclude_unset=True))
    print(Wider(f64=1, last=2).model_dump_json(exclude_unset=True))


if __name__ == "__main__":
    main()
