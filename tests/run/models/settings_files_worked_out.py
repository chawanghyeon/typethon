import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = "tt_kept_a.env"
FOLDER = Path("tt_kept")


class Named(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_prefix="KEPT_", extra="ignore")
    port: int = 1


class Joined(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ENV_FILE, FOLDER / "b.env"), extra="ignore")
    port: int = 2


class Chosen(BaseSettings):
    model_config = SettingsConfigDict(env_file=os.getenv("TT_KEPT_FILE", "tt_kept_none.env"), extra="ignore")
    kept_port: int = 3


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    Path(ENV_FILE).write_text("KEPT_PORT=80\nPORT=81\n")
    (FOLDER / "b.env").write_text("PORT=90\n")
    print(Named().port, Joined().port, Chosen().kept_port)
    (FOLDER / "b.env").unlink()
    print(Joined().port)
    Path(ENV_FILE).unlink()
    FOLDER.rmdir()
    print(Named().port)


if __name__ == "__main__":
    main()
