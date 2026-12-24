from typethon.libraries.dotenv.forms import MODULE, lower_dotenv
from typethon.middle.library import Library, Phase, Refusal, Stage, defined_in

KEY = "`{0}` of `dotenv` is not supported"
READ = "read the file with `dotenv_values(path)`"
WRITE = "write the file with `open`, as `.env` holds one `NAME=value` on each line"

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    refused={
        f"{MODULE}.get_key": Refusal(KEY.format("get_key"), f"{READ}, then `values.get(name)`"),
        f"{MODULE}.set_key": Refusal(KEY.format("set_key"), WRITE),
        f"{MODULE}.unset_key": Refusal(KEY.format("unset_key"), WRITE),
    },
    stages=(Stage(Phase.DECORATED, lower_dotenv),),
)
