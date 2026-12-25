from dataclasses import dataclass


@dataclass(frozen=True)
class Iri:
    value: str


@dataclass(frozen=True)
class TripleTerm:
    subject: "Term"
    predicate: Iri


Term = Iri | TripleTerm


@dataclass
class Triple:
    subject: Term


def parse_document(text: str) -> list[Triple]:
    return [Triple(Iri(text))]


def write_csv(triples: list[Triple], out: list[str]) -> None:
    for t in triples:
        out.append(str(t))


def main() -> None:
    triples = parse_document("a")
    out: list[str] = []
    write_csv(triples, out)
    print(out)


if __name__ == "__main__":
    main()
