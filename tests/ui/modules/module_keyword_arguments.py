def tags(label: str, **fields: str) -> str:
    return label + str(len(fields))
