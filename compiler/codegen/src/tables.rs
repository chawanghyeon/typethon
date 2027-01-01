use mir::types::syntax::diagnostics::{large, small};
use mir::types::{ClassId, Classes, FuncId};

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum Cell {
    Method(FuncId),
    Field(usize),
}

pub(crate) struct Tables {
    slots: Vec<usize>,
    fields: Vec<usize>,
    rows: Vec<Vec<Option<Cell>>>,
}

impl Tables {
    pub(crate) fn new(classes: &Classes) -> Self {
        let count = classes.0.iter().map(|class| class.slots.len()).max().unwrap_or(0);
        let mut made =
            Self { slots: Vec::new(), fields: Vec::new(), rows: vec![Vec::new(); classes.0.len()] };
        for slot in 0..count {
            let method = |class: usize| classes.0[class].slots.get(slot).copied().flatten().map(Cell::Method);
            let at = made.place(&method);
            made.slots.push(at);
        }
        for (number, (protocol, _)) in classes.protocol_fields().into_iter().enumerate() {
            let is_below = |class: &usize| classes.is_below(ClassId(small(*class)), protocol);
            let at = made.place(&|class| Some(class).filter(is_below).map(|_| Cell::Field(number)));
            made.fields.push(at);
        }
        made
    }

    fn place(&mut self, cell: &dyn Fn(usize) -> Option<Cell>) -> usize {
        let numbered = self.rows.iter_mut().enumerate();
        let mut users: Vec<_> = numbered.filter_map(|(class, row)| Some((cell(class)?, row))).collect();
        let is_taken = |(cell, row): &(Cell, &mut Vec<Option<Cell>>), at: usize| {
            row.get(at).copied().flatten().is_some_and(|held| held != *cell)
        };
        let mut at = 0;
        while users.iter().any(|user| is_taken(user, at)) {
            at += 1;
        }
        for (cell, row) in &mut users {
            row.resize(row.len().max(at + 1), None);
            row[at] = Some(*cell);
        }
        at
    }

    pub(crate) fn slot(&self, classes: &Classes, func: FuncId) -> usize {
        let held = |one: &Option<FuncId>| *one == Some(func);
        let slot = classes.0.iter().find_map(|class| class.slots.iter().position(held));
        slot.and_then(|slot| self.slots.get(slot)).copied().unwrap_or(0)
    }

    pub(crate) fn field(&self, number: usize) -> usize {
        self.fields.get(number).copied().unwrap_or(0)
    }

    pub(crate) fn row(&self, class: ClassId) -> &[Option<Cell>] {
        &self.rows[large(class.0)]
    }
}
