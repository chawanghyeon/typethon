use std::fs;
use std::path::Path;

use toml::{Table, Value};

use crate::Failure;

pub(crate) struct Limits(pub(crate) Table);

impl Limits {
    pub(crate) fn read(root: &Path) -> Result<Self, Failure> {
        Ok(Self(fs::read_to_string(root.join("limits.toml"))?.parse()?))
    }

    pub(crate) fn count(&self, table: &str, name: &str) -> usize {
        self.value(table, name).and_then(Value::as_integer).and_then(|n| usize::try_from(n).ok()).unwrap_or(0)
    }

    fn value(&self, table: &str, name: &str) -> Option<&Value> {
        self.0.get(table)?.get(name)
    }

    pub(crate) fn seconds(&self, stage: usize, name: &str) -> Option<f64> {
        (2..=stage).rev().find_map(|n| self.value(&format!("stage{n}"), name)?.as_float())
    }
}
