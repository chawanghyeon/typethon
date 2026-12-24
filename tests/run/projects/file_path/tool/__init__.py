import os
from pathlib import Path

HERE = Path(__file__).parent


def data_file(name: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
