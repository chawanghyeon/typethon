use std::collections::{BTreeMap, BTreeSet};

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

    pub(crate) fn add(&mut self, more: &Self) {
        for place in &more.places {
            if !self.places.contains(place) {
                self.places.push(place.clone());
            }
        }
        self.through.extend(more.through.iter().copied());
        self.changed.extend(
            more.changed.iter().filter(|one| !self.changed.contains(one)).cloned().collect::<Vec<_>>(),
        );
        let captured = more.captured.iter().filter(|one| !self.captured.contains(one));
        let captured: Vec<Place> = captured.cloned().collect();
        self.captured.extend(captured);
        extended(&mut self.copied, &more.copied);
        extended(&mut self.handed, &more.handed);
        self.closes |= more.closes;
        self.is_part |= more.is_part;
    }
}

fn extended(own: &mut Vec<Place>, more: &[Place]) -> bool {
    let before = own.len();
    for place in more {
        if !own.contains(place) {
            own.push(place.clone());
        }
    }
    own.len() > before
}

pub(crate) type State = BTreeMap<LocalId, Held>;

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
        let own = known.entry(*local).or_default();
        for place in &held.places {
            if !own.places.contains(place) {
                own.places.push(place.clone());
                grew = true;
            }
        }
        for one in &held.through {
            grew |= own.through.insert(*one);
        }
        grew |= extended(&mut own.changed, &held.changed);
        grew |= extended(&mut own.captured, &held.captured);
        grew |= extended(&mut own.copied, &held.copied);
        grew |= extended(&mut own.handed, &held.handed);
        grew |= held.closes && !own.closes;
        own.closes |= held.closes;
        grew |= held.is_part && !own.is_part;
        own.is_part |= held.is_part;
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
