use std::collections::BTreeMap;
use types::syntax::Name;
use types::{LocalId, Type};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Start {
    Local(LocalId),
    Global(usize),
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Spot {
    pub start: Start,
    pub fields: Vec<Name>,
}

pub type Narrowed = BTreeMap<Spot, Type>;

impl Spot {
    pub fn is_of(&self, locals: &[LocalId]) -> bool {
        matches!(self.start, Start::Local(local) if locals.contains(&local))
    }
}
