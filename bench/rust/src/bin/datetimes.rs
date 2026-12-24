use chrono::{Datelike, Duration, NaiveDate, NaiveDateTime};

fn first_day() -> NaiveDateTime {
    NaiveDate::from_ymd_opt(2020, 1, 1).unwrap().and_hms_opt(0, 0, 0).unwrap()
}

fn make_stamps(n: i64, mut seed: i64) -> Vec<String> {
    let start = first_day();
    let mut stamps = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let when = start + (Duration::minutes(seed % 2000000) + Duration::seconds(seed / 64 % 60));
        stamps.push(format!("{when:?}"));
    }
    stamps
}

fn due_date(when: NaiveDateTime) -> NaiveDateTime {
    let mut due = when + (Duration::days(i64::from(when.day() % 5 + 1)) + Duration::hours(8));
    let weekday = due.weekday().num_days_from_monday();
    if weekday >= 5 {
        due += Duration::days(i64::from(7 - weekday));
    }
    due
}

fn main() {
    let n_stamps = 6000;
    let stamps = make_stamps(n_stamps, 11);
    let mut by_weekday = vec![0i64; 7];
    let mut gap_seconds = 0;
    let mut previous = first_day();
    let mut last_label = String::new();
    for stamp in &stamps {
        let due = due_date(stamp.parse().unwrap());
        by_weekday[due.weekday().num_days_from_monday() as usize] += 1;
        let gap = due - previous;
        gap_seconds += gap.num_seconds().abs();
        previous = due;
        let label = due.format("%a %d %b %Y %H:%M").to_string();
        if label > last_label {
            last_label = label;
        }
    }
    println!("{:?} {}", by_weekday, gap_seconds);
    println!("{:?} {}", previous, last_label);
}
