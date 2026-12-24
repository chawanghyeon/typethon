use rust_decimal::{Decimal, RoundingStrategy};

fn make_lines(n: i64, mut seed: i64) -> Vec<String> {
    let mut lines = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let price = format!("{}.{:02}", seed % 900 + 10, seed / 7 % 100);
        let quantity = format!("{}.{:03}", seed / 11 % 40 + 1, seed / 13 % 1000);
        let rate = format!("0.{:04}", seed / 17 % 2000 + 100);
        lines.push(format!("{price};{quantity};{rate}"));
    }
    lines
}

fn to_cents(amount: Decimal) -> Decimal {
    amount.round_dp_with_strategy(2, RoundingStrategy::MidpointAwayFromZero)
}

fn main() {
    let n_lines = 10000;
    let mut taxes: Vec<Decimal> = Vec::new();
    let mut net_total = Decimal::new(0, 2);
    let mut largest = Decimal::new(0, 2);
    let mut large_orders = 0;
    let limit = Decimal::from(10000);
    for line in &make_lines(n_lines, 5) {
        let mut parts = line.split(';').map(|part| part.parse::<Decimal>().unwrap());
        let (price, quantity, rate) = (parts.next().unwrap(), parts.next().unwrap(), parts.next().unwrap());
        let net = to_cents(price * quantity);
        let tax = to_cents(net * rate);
        net_total += net;
        taxes.push(tax);
        if net > limit {
            large_orders += 1;
        }
        if net + tax > largest {
            largest = net + tax;
        }
    }
    let tax_total: Decimal = taxes.iter().sum();
    println!("{:.2} {:.2} {:.2}", net_total, tax_total, net_total + tax_total);
    println!("{:.2} {}", largest, large_orders);
}
