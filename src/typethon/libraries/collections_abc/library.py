from typethon.libraries.collections_abc.forms import complete_classes
from typethon.middle.library import Library, Phase, Stage

LIBRARY = Library("collections_abc", stages=(Stage(Phase.DECORATED, complete_classes),))
