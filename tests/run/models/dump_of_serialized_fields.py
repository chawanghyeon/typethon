from datetime import timedelta
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer, field_serializer


class Job(BaseModel):
    name: str
    wait: timedelta
    price: Annotated[Decimal, PlainSerializer(str, return_type=str)]

    @field_serializer("wait")
    def seconds(self, v: timedelta) -> float:
        return v.total_seconds()


class Plan(BaseModel):
    jobs: list[Job]


def main() -> None:
    job = Job(name="a", wait=timedelta(seconds=90), price=Decimal("1.50"))
    print(job.model_dump())
    print(job.model_dump_json())
    print(job.wait, job.price)
    print(Plan(jobs=[job]).model_dump())


if __name__ == "__main__":
    main()
