mod inner {
    pub fn seen() {}
}

pub fn raw(at: *const u8) -> u8 {
    unsafe { *at }
}

pub fn taken(value: Option<u32>) -> u32 {
    value.unwrap()
}

pub fn wanted(value: Option<u32>) -> u32 {
    value.expect("a value")
}

pub fn stops() {
    panic!("no");
}

pub fn later() {
    todo!()
}

pub fn never() {
    unreachable!()
}

pub fn missing() {
    unimplemented!()
}

pub fn ends() {
    std::process::exit(1);
}

pub fn shorter(value: u64) -> u32 {
    value as u32
}

pub fn unsigned(value: i64) -> u64 {
    value as u64
}

pub fn signed(value: u64) -> i64 {
    value as i64
}

pub fn rounded(value: u64) -> f64 {
    value as f64
}

#[allow(clippy::panic)]
pub fn silent() {}

pub fn six(_: u8, _: u8, _: u8, _: u8, _: u8, _: u8) {}

fn unused() {}
