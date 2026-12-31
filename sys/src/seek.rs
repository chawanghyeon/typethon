const WIDE: usize = 16;

fn hits(text: &[u8; WIDE], byte: u8) -> [u8; WIDE] {
    let mut found = [0; WIDE];
    for (into, one) in found.iter_mut().zip(text) {
        *into = u8::from(*one == byte);
    }
    found
}

fn both(one: [u8; WIDE], other: [u8; WIDE]) -> u128 {
    u128::from_le_bytes(one) & u128::from_le_bytes(other)
}

fn near(text: &[u8], at: usize) -> Option<&[u8; WIDE]> {
    text.get(at..at + WIDE)?.try_into().ok()
}

pub(crate) fn sought(text: &[u8], part: &[u8]) -> Option<usize> {
    let (Some(first), Some(last)) = (part.first(), part.last()) else {
        return Some(0);
    };
    let most = text.len().checked_sub(part.len())?;
    let mut at = 0;
    while let (Some(ones), Some(others)) = (near(text, at), near(text, at + part.len() - 1)) {
        let mut found = both(hits(ones, *first), hits(others, *last));
        while found != 0 {
            let place = at + usize::try_from(found.trailing_zeros() / 8).unwrap_or(0);
            if text[place..].starts_with(part) {
                return Some(place);
            }
            found &= found - 1;
        }
        at += WIDE;
    }
    (at..=most).find(|at| text[*at] == *first && text[*at..].starts_with(part))
}

pub(crate) struct Parts<'t> {
    text: &'t [u8],
    part: &'t [u8],
    at: usize,
}

pub(crate) fn all<'t>(text: &'t str, part: &'t str) -> Parts<'t> {
    Parts { text: text.as_bytes(), part: part.as_bytes(), at: 0 }
}

impl Iterator for Parts<'_> {
    type Item = usize;

    fn next(&mut self) -> Option<usize> {
        let found = self.at + sought(self.text.get(self.at..)?, self.part)?;
        self.at = found + self.part.len();
        Some(found)
    }
}
