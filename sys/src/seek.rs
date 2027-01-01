const WIDE: usize = 16;

#[cfg(target_arch = "aarch64")]
const BITS: u32 = 4;
#[cfg(target_arch = "x86_64")]
const BITS: u32 = 1;

#[cfg(target_arch = "aarch64")]
#[inline]
fn hits(text: &[u8; WIDE], other: &[u8; WIDE], first: u8, last: u8) -> u64 {
    use std::arch::aarch64 as neon;
    unsafe {
        let ones = neon::vceqq_u8(neon::vld1q_u8(text.as_ptr()), neon::vdupq_n_u8(first));
        let others = neon::vceqq_u8(neon::vld1q_u8(other.as_ptr()), neon::vdupq_n_u8(last));
        let found = neon::vreinterpretq_u16_u8(neon::vandq_u8(ones, others));
        neon::vget_lane_u64::<0>(neon::vreinterpret_u64_u8(neon::vshrn_n_u16::<4>(found)))
            & 0x1111_1111_1111_1111
    }
}

#[cfg(target_arch = "x86_64")]
#[inline]
fn hits(text: &[u8; WIDE], other: &[u8; WIDE], first: u8, last: u8) -> u64 {
    use std::arch::x86_64 as sse;
    unsafe {
        let same = |from: &[u8; WIDE], byte: u8| {
            sse::_mm_cmpeq_epi8(
                sse::_mm_loadu_si128(from.as_ptr().cast()),
                sse::_mm_set1_epi8(byte.cast_signed()),
            )
        };
        let found = sse::_mm_movemask_epi8(sse::_mm_and_si128(same(text, first), same(other, last)));
        u64::from(found.cast_unsigned())
    }
}

#[inline]
fn near(text: &[u8], at: usize) -> Option<&[u8; WIDE]> {
    text.get(at..)?.first_chunk()
}

#[inline]
pub(crate) fn sought(text: &[u8], part: &[u8]) -> Option<usize> {
    if part.is_empty() { Some(0) } else { Parts::new(text, part).next() }
}

pub(crate) struct Parts<'t> {
    text: &'t [u8],
    part: &'t [u8],
    at: usize,
    next: usize,
    found: u64,
    base: usize,
}

pub(crate) fn all<'t>(text: &'t str, part: &'t str) -> Parts<'t> {
    Parts::new(text.as_bytes(), part.as_bytes())
}

impl<'t> Parts<'t> {
    #[inline]
    fn new(text: &'t [u8], part: &'t [u8]) -> Self {
        Self { text, part, at: 0, next: 0, found: 0, base: 0 }
    }

    #[inline]
    fn is_at(&self, place: usize) -> bool {
        self.part.len() < 3 || self.text[place..].starts_with(self.part)
    }

    fn in_short(&mut self, most: usize, ends: [u8; 2]) -> Option<usize> {
        let others = &self.text[self.part.len() - 1..];
        let mut pairs = self.text.iter().zip(others).enumerate().take(most + 1).skip(self.at);
        let is_found = |(at, (one, other)): &(usize, (&u8, &u8))| [**one, **other] == ends && self.is_at(*at);
        let (found, _) = pairs.find(is_found)?;
        self.at = found + self.part.len();
        Some(found)
    }
}

impl Iterator for Parts<'_> {
    type Item = usize;

    #[inline]
    fn next(&mut self) -> Option<usize> {
        let [first, rest @ ..] = self.part else {
            return None;
        };
        let last = rest.last().unwrap_or(first);
        let most = self.text.len().checked_sub(self.part.len())?;
        let Some(edge) = (most + 1).checked_sub(WIDE) else {
            return self.in_short(most, [*first, *last]);
        };
        loop {
            while self.found != 0 {
                let place = self.base + (self.found.trailing_zeros() / BITS) as usize;
                self.found &= self.found - 1;
                if place >= self.at && self.is_at(place) {
                    self.at = place + self.part.len();
                    return Some(place);
                }
            }
            if self.next > most {
                return None;
            }
            self.base = self.next.min(edge);
            self.next += WIDE;
            let other = near(self.text, self.base + rest.len())?;
            self.found = hits(near(self.text, self.base)?, other, *first, *last);
        }
    }
}
