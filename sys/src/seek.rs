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

fn in_short(text: &[u8], part: &[u8], ends: [u8; 2]) -> Option<usize> {
    let last = part.len() - 1;
    (0..=text.len() - part.len())
        .find(|at| [text[*at], text[*at + last]] == ends && text[*at..].starts_with(part))
}

pub(crate) fn sought(text: &[u8], part: &[u8]) -> Option<usize> {
    let [first, rest @ ..] = part else {
        return Some(0);
    };
    let last = rest.last().unwrap_or(first);
    let most = text.len().checked_sub(part.len())?;
    let Some(edge) = (most + 1).checked_sub(WIDE) else {
        return in_short(text, part, [*first, *last]);
    };
    let mut at = 0;
    while at <= most {
        let from = at.min(edge);
        let mut found = hits(near(text, from)?, near(text, from + rest.len())?, *first, *last);
        while found != 0 {
            let place = from + (found.trailing_zeros() / BITS) as usize;
            if rest.len() < 2 || text[place..].starts_with(part) {
                return Some(place);
            }
            found &= found - 1;
        }
        at += WIDE;
    }
    None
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
