import mimetypes
import tempfile
from pathlib import Path


def main() -> None:
    types = mimetypes.MimeTypes()
    for name in ("a.html", "b.tar.gz", "c.tgz", "d", ".png", "e.PNG", "f.jpg", "data:,x", "data:image/png;base64,x"):
        print(name, types.guess_type(name), types.guess_type(name, strict=False))
    print(types.guess_extension("image/jpeg"), types.guess_all_extensions("text/plain")[:2])
    types.add_type("text/x-mine", ".mine")
    print(types.guess_type(Path("x") / "y.mine"), types.guess_extension("text/x-mine"))
    with tempfile.TemporaryDirectory() as folder:
        table = Path(folder) / "types"
        table.write_text("# none\ntext/other oth oth2 # more\n")
        types.read(str(table))
    print(types.guess_all_extensions("text/other"), mimetypes.guess_type("x.css"))
    print(types.suffix_map[".tgz"], types.encodings_map[".gz"])


if __name__ == "__main__":
    main()
