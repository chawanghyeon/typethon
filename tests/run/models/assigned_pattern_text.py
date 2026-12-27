from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Rule(BaseModel):
    model_config = ConfigDict(validate_assignment=True, title="self.code")

    code: str = Field(pattern="^self.code$")
    title: str = Field(default="self.title", max_length=12)


def assign(rule_code: str) -> str:
    rule = Rule(code="self.code")
    try:
        rule.code = rule_code
    except ValidationError as e:
        return str(e)
    return repr(rule)


def main() -> None:
    print(assign("self.code"))
    print(assign("selfxcode"))
    print(assign("_new"))
    try:
        print(Rule(code="_new"))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
