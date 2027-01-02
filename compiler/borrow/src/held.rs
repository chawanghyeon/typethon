use std::collections::{BTreeMap, BTreeSet};
use std::rc::Rc;

use mir::types::LocalId;
use mir::{Inside, Place};

#[derive(Clone, Default, PartialEq)]
pub(crate) struct Held {
    pub(crate) places: Vec<Place>,
    pub(crate) through: BTreeSet<LocalId>,
    pub(crate) changed: Vec<Place>,
    pub(crate) captured: Vec<Place>,
    pub(crate) copied: Vec<Place>,
    pub(crate) handed: Vec<Place>,
    pub(crate) closes: bool,
    pub(crate) is_part: bool,
}

impl Held {
    pub(crate) fn holds(&self) -> bool {
        self.closes
            || [&self.places, &self.copied, &self.changed, &self.handed]
                .into_iter()
                .any(|one| !one.is_empty())
    }

    pub(crate) fn let_go(self, lets_go: bool) -> Self {
        if lets_go { Self { handed: self.places, ..Self::default() } } else { self }
    }

    fn has_all(&self, more: &Self) -> bool {
        let pairs = [
            (&self.places, &more.places),
            (&self.changed, &more.changed),
            (&self.captured, &more.captured),
            (&self.copied, &more.copied),
            (&self.handed, &more.handed),
        ];
        let has_marks = (self.closes || !more.closes) && (self.is_part || !more.is_part);
        has_marks
            && self.through.is_superset(&more.through)
            && pairs.iter().all(|(own, more)| more.iter().all(|one| own.contains(one)))
    }

    pub(crate) fn add(&mut self, more: &Self) {
        self.through.extend(&more.through);
        extended(&mut self.places, &more.places);
        extended(&mut self.changed, &more.changed);
        extended(&mut self.captured, &more.captured);
        extended(&mut self.copied, &more.copied);
        extended(&mut self.handed, &more.handed);
        self.closes |= more.closes;
        self.is_part |= more.is_part;
    }
}

fn extended(own: &mut Vec<Place>, more: &[Place]) {
    for place in more {
        if !own.contains(place) {
            own.push(place.clone());
        }
    }
}

pub(crate) type State = BTreeMap<LocalId, Rc<Held>>;

const DEEPEST: usize = 6;
const MOST: usize = 24;

pub(crate) fn shortened(places: impl Iterator<Item = Place>) -> Vec<Place> {
    let cut = |places: &mut Vec<Place>, long: usize| {
        let mut out: Vec<Place> = Vec::new();
        for mut place in std::mem::take(places) {
            place.path.truncate(long);
            if !out.contains(&place) {
                out.push(place);
            }
        }
        *places = out;
    };
    let mut all = places.collect();
    cut(&mut all, DEEPEST);
    if all.len() > MOST {
        cut(&mut all, 1);
    }
    all
}

pub(crate) fn joined(start: &mut Option<State>, now: &State) -> bool {
    let Some(known) = start else {
        *start = Some(now.clone());
        return true;
    };
    let mut grew = false;
    for (local, held) in now {
        let Some(own) = known.get_mut(local) else {
            known.insert(*local, Rc::clone(held));
            grew |= **held != Held::default();
            continue;
        };
        if !Rc::ptr_eq(own, held) && !own.has_all(held) {
            Rc::make_mut(own).add(held);
            grew = true;
        }
    }
    grew
}

pub(crate) fn overlap(a: &Place, b: &Place) -> bool {
    let differs =
        |(a, b): (&Inside, &Inside)| matches!((a, b), (Inside::Field(a), Inside::Field(b)) if a != b);
    let turns = |(a, b): (&Inside, &Inside)| matches!((a, b), (Inside::Open(a), Inside::Open(b)) if a != b);
    let mut pairs = a.path.iter().zip(&b.path);
    a.root == b.root && !pairs.by_ref().take_while(|pair| !turns(*pair)).any(differs)
}

pub(crate) fn whole(place: &Place) -> bool {
    place.path.is_empty()
}
