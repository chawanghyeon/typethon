# Ownership trials

The two rules hold: value semantics (a variable owns its value, assignment moves it) and exclusive access (a value
borrowed as `inout` is reachable through one path only for the length of the borrow). Three real programs compiled
under them without a change, eight Python habits were rejected, and every rejected habit was either kept rejected for
the same reason Rust rejects it, or accepted by extending borrows that already exist to local names. No program
needed a garbage collector, reference counting or a new user-facing concept. Later work accepted more of them: only
case 6 is rejected today, and each other case says what holds now.

## Programs that compiled without a change

| program | test | what it exercises |
|---|---|---|
| breadth-first search | `tests/run/programs/graph_bfs.py` | a graph as `list[list[int]]`, edges added through `inout`, a queue as a list and a head index |
| stack machine | `tests/run/programs/stack_vm.py` | a list of instruction records read by index, a value stack, jumps |
| recursive tree | `tests/run/programs/token_tree.py` | a class holding `list[Node]`, a recursive parser and a recursive sum |

## Python habits the compiler rejected

Each case was run through `typethon check` on 2026-12-04; the error is the compiler's output of that day.

### 1. Naming an element or a field

```python
ins = code[pc]
op = code[pc].op
```

`error: cannot move out of a field or a list element; use .copy()`

Decision: accept. The name becomes a read borrow of the place, and the root (`code`) cannot change until the name's
last use. This is the loop-variable rule applied to a local name. It costs a pointer, nothing else. Rust does the
same with `let ins = &code[pc]` and non-lexical lifetimes (RFC 2094); Hylo does it with `let` bindings, which are
borrows. It needs liveness, so it lands with the borrow checker of the rewrite.

### 2. Changing an element through the loop variable

```python
for p in ps:
    p.x += p.vx
```

`error: cannot change loop variable p; it borrows a list element`

Decision: accept changes through fields and `inout` arguments; reassigning `p` stays rejected. The loop variable
becomes an `inout` borrow when the body changes it, and the list is already frozen for the loop. CPython prints the
same result because its loop variable refers to the same object. Rust spells it `for p in ps.iter_mut()`.

### 3. Returning a field from a function

```python
def name_of(p: Person) -> str:
    return p.name
```

`error: cannot move out of a field or a list element; use .copy()`

Decision: keep rejected; write `str(p.name)`, the copy CPython also accepts. Returning a borrow needs either Rust's lifetime elision (RFC 141) or
Hylo's subscripts, and both add a rule for the reader of a signature. Revisit only if a benchmark shows the copy.

Today: accepted. A `str`, which never changes, is copied, and a list, dict or object is lent to the caller, whose
borrow the compiler learns from the `return`, so the signature gains no rule (`tests/run/ownership/lending_functions.py`).

### 4. Swapping or reordering elements that are not copied

```python
xs[0], xs[1] = xs[1], xs[0]
```

`error: can only assign to a variable, a field or a list element`

The temporary-variable version was rejected by case 1, and sorting a `list[str]` was impossible without copies.

Decision: accept. A tuple assignment whose two sides name the same two places compiles to a swap, and `pop(i)` and
`insert(i, v)` move elements out and in. Rust provides `slice::swap`, `Vec::remove` and `Vec::insert` for the same
reason. CPython prints the same result.

### 5. Returning an element to change it

```python
acct = find(accts, "lee")
acct.balance += 5
```

`error: cannot move out of loop variable a; use a.copy()`

Decision: keep rejected; return the index. In CPython `acct` aliases the list element, and an alias that outlives
the call cannot be proven safe without lifetimes or reference counting. Rust programs use indices or generational
handles (the `slotmap` crate) for the same structures. A search that can fail needs `int | None`, listed under
missing features.

Today: accepted. The call lends the element, as `fn find(&mut self) -> &mut Account` does in Rust, and `accts` cannot
change until the last use of `acct`.

### 6. Changing the receiver inside its own argument

```python
stack.append(stack.pop() - 1)
```

`error: stack is borrowed by another argument of this call`

Decision: keep rejected; use a temporary. Rust rejects `v.push(v.pop().unwrap() - 1)` with E0499 (checked with
rustc). Accepting it would require the receiver's address to be taken after the arguments run, and a receiver such
as `xs[i]` moves when an argument grows `xs`.

Today: accepted when the receiver, or any list, dict or object argument, is a variable or a field of one. Its address is
taken after the later arguments ran (`in_order` of `mir/build_places.py`), and the call is rejected when one of them can
give that variable or field another value, because CPython would still use the first. A `str` or another value that
cannot change is copied before the call that changes what holds it. A receiver such as `xs[i]` stays rejected.

### 7. Methods

```python
class Account:
    balance: int

    def deposit(self, n: int) -> None:
        self.balance += n
```

`error: a class body holds only field annotations like x: int`

Decision: add methods with the parameter rules unchanged. `self` is a read borrow; `self: inout[Self]` and
`self: own[Self]` change it, with `Self` from PEP 673. The mode is written, not inferred, as Rust (`&mut self`) and
Swift (`mutating`) write it, so a change to a method body never changes its callers.

Today: methods are in place, and a parameter or `self` written without a mode takes the one its body needs
(`middle/modes.py`); a written mode is checked against the body.

### 8. Strings and dictionaries

```python
counts: dict[str, int] = {}
for w in text.split():
    counts[w] = counts.get(w, 0) + 1
print(text[0])
```

`error: unknown type dict[str, int]`

Decision: missing features, no rule change. A dictionary value is a place like a list element, so `d[k].append(x)`
is an `inout` borrow and a missing key stops the program as CPython raises `KeyError`. Swift's
`d[k, default: 0] += 1` changes the value in place the same way. `s[i]`, `s[a:b]` and `s.split()` return new
strings, as CPython does.

## Missing features found

- `str` indexing, slicing, iteration, `split`, `join`: done, `tests/run/strings/string_parts.py`
- `dict[K, V]`: done, `tests/run/collections/dicts.py`
- tuples beyond the swap in case 4, for multiple return values: done, `tests/run/collections/tuples.py`
- `T | None`, for searches that can fail: done, `tests/run/optionals/optionals.py`
- methods, case 7: done, `tests/run/classes/methods.py`

## What changes in the rules

| rule | before | after |
|---|---|---|
| where a borrow lives | function arguments and `for` loop variables | also local names bound to a field or an element, until their last use |
| loop variable | read-only | changes through fields and `inout` arguments allowed; reassignment rejected |
| moving out of a list | only `pop()` from the end | also `pop(i)`, and swapping two elements |

All three are in place. `mir/borrowck.py` checks them on MIR with liveness and loan dataflow, and
`tests/run/ownership/local_borrows.py`, `tests/run/ownership/mutable_loop.py` and `tests/run/ownership/swaps.py` print what CPython prints.

Case 1 needed one more rule from Rust's non-lexical lifetimes: a borrow stays live while any reference taken
through it is live. Without it, `show(first, grow(names))` passed `first` on while `grow` reallocated `names`, and
AddressSanitizer reported a use after free. `tests/run/ownership/inferred_modes.py` keeps it sound: the text the name borrows is copied where the list changes.
