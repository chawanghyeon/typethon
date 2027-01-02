use std::collections::BTreeSet;
use std::hash::{DefaultHasher, Hash, Hasher};

const DONE: usize = usize::MAX;

pub(crate) fn digest(of: impl Hash) -> u64 {
    let mut hasher = DefaultHasher::new();
    of.hash(&mut hasher);
    hasher.finish()
}

struct Walk<'a> {
    links: &'a [&'a [usize]],
    places: Vec<usize>,
    open: Vec<usize>,
    bounds: Vec<usize>,
    circles: Vec<Vec<usize>>,
}

impl Walk<'_> {
    fn enter(&mut self, at: usize) {
        self.open.push(at);
        self.places[at] = self.open.len();
        self.bounds.push(self.open.len());
    }

    fn is_new(&mut self, to: usize) -> bool {
        let place = self.places.get(to).copied().unwrap_or(DONE);
        while place != 0 && self.bounds.last().is_some_and(|bound| *bound > place) {
            self.bounds.pop();
        }
        place == 0
    }

    fn leave(&mut self, at: usize) {
        let place = self.places[at];
        if self.bounds.last() == Some(&place) {
            self.bounds.pop();
            let circle = self.open.split_off(place - 1);
            circle.iter().for_each(|one| self.places[*one] = DONE);
            self.circles.push(circle);
        }
    }

    fn from(&mut self, start: usize) {
        let mut waiting = vec![(start, 0)];
        while let Some((at, next)) = waiting.pop() {
            if next == 0 {
                self.enter(at);
            }
            let Some(to) = self.links[at].get(next).copied() else {
                self.leave(at);
                continue;
            };
            waiting.push((at, next + 1));
            if self.is_new(to) {
                waiting.push((to, 0));
            }
        }
    }
}

fn circles(links: &[&[usize]]) -> Vec<Vec<usize>> {
    let (places, open, bounds) = (vec![0; links.len()], Vec::new(), Vec::new());
    let mut walk = Walk { links, places, open, bounds, circles: Vec::new() };
    for start in 0..links.len() {
        if walk.places[start] == 0 {
            walk.from(start);
        }
    }
    walk.circles
}

pub(crate) fn digests(links: &[&[usize]], own: &[u64]) -> Vec<u64> {
    let mut found = own.to_vec();
    for circle in circles(links) {
        let mut count = 0;
        loop {
            let next = |at: &usize| {
                let parts = links[*at].iter().map(|to| found.get(*to).copied());
                digest((own[*at], parts.collect::<Vec<_>>()))
            };
            let all: Vec<u64> = circle.iter().map(next).collect();
            circle.iter().zip(&all).for_each(|(at, digest)| found[*at] = *digest);
            let apart: BTreeSet<u64> = all.into_iter().collect();
            if apart.len() == count {
                circle.iter().for_each(|at| found[*at] = digest((found[*at], circle.len(), &apart)));
                break;
            }
            count = apart.len();
        }
    }
    found
}
