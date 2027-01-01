use std::collections::BTreeSet;
use std::hash::{DefaultHasher, Hash, Hasher};

#[derive(Default)]
pub(crate) struct Marks(BTreeSet<u64>);

impl Marks {
    pub(crate) fn number(&mut self, text: &str, most: u64) -> u64 {
        let mut hasher = DefaultHasher::new();
        text.hash(&mut hasher);
        let mut number = hasher.finish() % most;
        while !self.0.insert(number) {
            number += 1;
        }
        number
    }

    pub(crate) fn mark(&mut self, text: &str) -> String {
        format!("{:x}", self.number(text, u64::MAX / 2))
    }
}
