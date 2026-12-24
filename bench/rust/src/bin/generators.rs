use std::cell::Cell;
use std::ops::Range;

fn numbers(n: i64, mut seed: i64) -> impl Iterator<Item = i64> {
    (0..n).map(move |_| {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        seed
    })
}

fn small(n: i64, seed: i64) -> impl Iterator<Item = i64> {
    numbers(n, seed).map(|x| x / 7 % 1000)
}

fn evens(n: i64, seed: i64) -> impl Iterator<Item = i64> {
    small(n, seed).filter(|x| x % 2 == 0)
}

fn running_totals(n: i64, seed: i64) -> impl Iterator<Item = i64> {
    evens(n, seed).scan(0, |total, x| {
        *total = (*total + x) % 10007;
        Some(*total)
    })
}

fn pairs(n: i64, seed: i64) -> impl Iterator<Item = (i64, i64)> {
    running_totals(n, seed).scan(0, |previous, x| {
        let before = std::mem::replace(previous, x);
        Some((before, x))
    })
}

fn labels(n: i64, seed: i64) -> impl Iterator<Item = String> {
    evens(n, seed).map(|x| format!("item-{x}"))
}

struct Squares<'a> {
    range: Range<i64>,
    closed: &'a Cell<i64>,
}

impl Iterator for Squares<'_> {
    type Item = i64;

    fn next(&mut self) -> Option<i64> {
        self.range.next().map(|i| i * i % 101)
    }
}

impl Drop for Squares<'_> {
    fn drop(&mut self) {
        self.closed.set(self.closed.get() + 1);
    }
}

fn squares(start: i64, count: i64, closed: &Cell<i64>) -> Squares<'_> {
    Squares { range: start..start + count, closed }
}

fn count_rises(n: i64, seed: i64) -> i64 {
    let mut rises = 0;
    for (before, after) in pairs(n, seed) {
        if after > before {
            rises += 1;
        }
    }
    rises
}

fn sum_until_large(groups: i64, closed: &Cell<i64>) -> i64 {
    let mut total = 0;
    for group in 0..groups {
        for square in squares(group, 8, closed) {
            if square > 90 {
                break;
            }
            total += square;
        }
    }
    total
}

fn main() {
    let n_items = 30000;
    let closed = Cell::new(0);
    let total: i64 = evens(n_items, 1).sum();
    let rises = count_rises(n_items, 2);
    let letters: usize = labels(n_items, 3).map(|label| label.len()).sum();
    let partial = sum_until_large(n_items / 8, &closed);
    println!("{} {} {} {} {}", total, rises, letters, partial, closed.get());
}
