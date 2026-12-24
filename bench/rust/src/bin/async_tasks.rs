use tokio::sync::mpsc;
use tokio::task;

const BATCH: i64 = 100;

async fn work(n: i64, steps: i64) -> i64 {
    let mut value = n;
    for _ in 0..steps {
        task::yield_now().await;
        value = (value * 31 + n) % 1000003;
    }
    value
}

async fn run_tasks(n: i64) -> i64 {
    let mut total = 0;
    for start in (0..n).step_by(BATCH as usize) {
        let end = (start + BATCH).min(n);
        let tasks: Vec<_> = (start..end).map(|i| tokio::spawn(work(i, 3))).collect();
        for task in tasks {
            let value = task.await.unwrap();
            total = (total * 31 + value) % 1000003;
        }
    }
    total
}

async fn gather_all(n: i64) -> i64 {
    let mut total = 0;
    for start in (0..n).step_by(BATCH as usize) {
        let end = (start + BATCH).min(n);
        let tasks: Vec<_> = (start..end).map(|i| tokio::spawn(work(i, 2))).collect();
        let mut values = Vec::with_capacity(tasks.len());
        for task in tasks {
            values.push(task.await.unwrap());
        }
        total += values.iter().sum::<i64>();
    }
    total
}

async fn produce(queue: mpsc::Sender<i64>, n: i64, mut seed: i64) -> i64 {
    let mut sent = 0;
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let item = seed % 1000;
        sent += item;
        queue.send(item).await.unwrap();
    }
    sent
}

async fn consume(mut queue: mpsc::Receiver<i64>) -> i64 {
    let mut checksum = 0;
    while let Some(item) = queue.recv().await {
        checksum = (checksum * 31 + item) % 1000003;
    }
    checksum
}

#[tokio::main(flavor = "current_thread")]
async fn main() {
    let n_tasks = 3000;
    let total = run_tasks(n_tasks).await;
    let gathered = gather_all(n_tasks).await;
    let (sender, receiver) = mpsc::channel(16);
    let producer = tokio::spawn(produce(sender, n_tasks, 7));
    let checksum = consume(receiver).await;
    let sent = producer.await.unwrap();
    println!("{} {} {} {}", total, gathered, checksum, sent);
}
