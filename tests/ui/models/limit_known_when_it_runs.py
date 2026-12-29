import os

from pydantic import BaseModel, Field, field_validator

LIMIT = int(os.environ.get("LIMIT", "4000"))


class Memory(BaseModel):
    content: str = Field(..., max_length=LIMIT)
    tags: list[str] = []
    note: str | None = None

    @field_validator("content")
    @classmethod
    def clean_content(cls, v):
        return v.strip()

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v):
        return [t.strip() for t in v]

    @field_validator("note")
    @classmethod
    def clean_note(cls, v):
        return v.strip() if v is not None else v


def main():
    m = Memory(content=" a ", tags=[" x"], note=" b ")
    print(m.content, m.tags, m.note)


if __name__ == "__main__":
    main()
