# package-object

A compiled module may call an installed Python package, such as numpy. What the package gives is an object of Python: any call may change it, through any name, and nothing says what it holds. So it never gets a name in a typethon file. It may stand between the calls of one expression, and it ends as a number, a text, a list or a dict: write the type of the variable that takes it, or `float(...)`, `int(...)`, `str(...)` around it. A value that lives longer, as an array or a database connection, stays in a Python file that calls the module.

## Rejected

```python module
import numpy as np


def mean_of_squares(xs: list[float]) -> float:
    a = np.array(xs.copy())
    return float(np.square(a).mean())
```

## Accepted

```python module
import numpy as np


def mean_of_squares(xs: list[float]) -> float:
    return float(np.square(np.array(xs.copy())).mean())
```
