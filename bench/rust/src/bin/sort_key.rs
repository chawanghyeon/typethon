use std::cmp::Reverse;

fn make_numbers(n: i64, mut seed: i64) -> Vec<i64> {
    let mut numbers = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        numbers.push(seed);
    }
    numbers
}

fn make_names(n: i64, mut seed: i64) -> Vec<String> {
    let stems = ["Alpha", "beta", "Gamma", "delta", "Epsilon", "zeta", "Eta"];
    let mut names = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        names.push(format!("{}{}", stems[seed as usize % stems.len()], seed / 7 % 1000003));
    }
    names
}

fn number_check(numbers: &[i64]) -> i64 {
    let mut check: i64 = 0;
    for number in numbers {
        check = (check * 31 + number) % 1000000007;
    }
    check
}

fn name_check(names: &[String]) -> i64 {
    let mut check: i64 = 0;
    for name in names {
        check = (check * 31 + name.len() as i64) % 1000000007;
    }
    check
}

fn main() {
    let n_items = 10000;
    let middle = n_items as usize / 2;
    let last = n_items as usize - 1;
    let mut numbers = make_numbers(n_items, 42);
    numbers.sort_by_key(|number| number % 100000);
    println!("{} {} {}", numbers[0], numbers[last], number_check(&numbers));
    let mut by_thousands = numbers.clone();
    by_thousands.sort_by_key(|number| Reverse(number / 1000));
    println!("{} {} {}", by_thousands[0], by_thousands[last], number_check(&by_thousands));
    let mut names = make_names(n_items, 7);
    names.sort_by_cached_key(|name| name.to_lowercase());
    println!("{} {} {} {}", names[0], names[middle], names[last], name_check(&names));
    let mut by_length = names.clone();
    by_length.sort_by_key(|name| Reverse(name.len()));
    println!("{} {} {} {}", by_length[0], by_length[middle], by_length[last], name_check(&by_length));
}
