struct Record {
    number: i64,
    balance: i64,
    changes: i64,
}

impl Record {
    fn new(number: i64, balance: i64) -> Self {
        Record { number, balance, changes: 0 }
    }
}

trait Account {
    fn record(&self) -> &Record;

    fn record_mut(&mut self) -> &mut Record;

    fn deposit(&mut self, amount: i64) {
        let record = self.record_mut();
        record.balance += amount;
        record.changes += 1;
    }

    fn close_month(&mut self) -> i64 {
        0
    }
}

struct Plain {
    record: Record,
}

impl Account for Plain {
    fn record(&self) -> &Record {
        &self.record
    }

    fn record_mut(&mut self) -> &mut Record {
        &mut self.record
    }
}

struct Savings {
    record: Record,
    rate: i64,
}

impl Account for Savings {
    fn record(&self) -> &Record {
        &self.record
    }

    fn record_mut(&mut self) -> &mut Record {
        &mut self.record
    }

    fn close_month(&mut self) -> i64 {
        let interest = self.record.balance * self.rate / 1200;
        self.record.balance += interest;
        self.record.changes += 1;
        interest
    }
}

struct Checking {
    record: Record,
    fee: i64,
}

impl Account for Checking {
    fn record(&self) -> &Record {
        &self.record
    }

    fn record_mut(&mut self) -> &mut Record {
        &mut self.record
    }

    fn close_month(&mut self) -> i64 {
        if self.record.balance >= 5000 {
            return 0;
        }
        self.record.balance -= self.fee;
        self.record.changes += 1;
        -self.fee
    }
}

fn make_accounts(n: i64, mut seed: i64) -> Vec<Box<dyn Account>> {
    let mut accounts: Vec<Box<dyn Account>> = Vec::new();
    for number in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let record = Record::new(number, seed / 65536 % 10000);
        let kind = seed % 5;
        if kind < 2 {
            accounts.push(Box::new(Savings { record, rate: 1 + seed % 7 }));
        } else if kind < 4 {
            accounts.push(Box::new(Checking { record, fee: 5 + seed % 11 }));
        } else {
            accounts.push(Box::new(Plain { record }));
        }
    }
    accounts
}

fn run_year(accounts: &mut [Box<dyn Account>]) -> i64 {
    let mut paid = 0;
    for month in 0..12 {
        for account in accounts.iter_mut() {
            let amount = month * 10 + account.record().number % 100;
            account.deposit(amount);
            paid += account.close_month();
        }
    }
    paid
}

fn main() {
    let n_accounts = 10000;
    let mut accounts = make_accounts(n_accounts, 42);
    let paid = run_year(&mut accounts);
    let mut balance = 0;
    let mut changes = 0;
    for account in &accounts {
        balance += account.record().balance;
        changes += account.record().changes;
    }
    println!("{} {} {}", paid, balance, changes);
}
