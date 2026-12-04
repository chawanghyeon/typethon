import ast


def rename_targets(e: ast.ListComp | ast.GeneratorExp, suffix: str) -> None:
    names = {n.id for g in e.generators for n in ast.walk(g.target) if isinstance(n, ast.Name)}
    gens = e.generators
    roots = [e.elt, *(g.target for g in gens), *(c for g in gens for c in g.ifs), *(g.iter for g in gens[1:])]
    for root in roots:
        for n in ast.walk(root):
            if isinstance(n, ast.Name) and n.id in names:
                n.id += suffix
