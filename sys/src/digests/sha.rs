use super::lanes;
use super::tables::{CUBES, ROOTS};

const LINEAR: [u32; 5] = [0x6745_2301, 0xefcd_ab89, 0x98ba_dcfe, 0x1032_5476, 0xc3d2_e1f0];
const ADDED: [u32; 4] = [0x5a82_7999, 0x6ed9_eba1, 0x8f1b_bcdc, 0xca62_c1d6];

pub(super) fn low(word: u64) -> u32 {
    let [a, b, c, d, ..] = word.to_le_bytes();
    u32::from_le_bytes([a, b, c, d])
}

pub(super) fn start_1(words: &mut [u64; 25]) {
    words.iter_mut().zip(LINEAR).for_each(|(word, known)| *word = u64::from(known));
}

pub(super) fn start(words: &mut [u64; 25], is_narrow: bool, is_whole: bool) {
    let roots = if is_whole { &ROOTS[..8] } else { &ROOTS[8..] };
    for (word, root) in words.iter_mut().zip(roots) {
        *word = match (is_narrow, is_whole) {
            (true, true) => root >> 32,
            (true, false) => root & 0xffff_ffff,
            _ => *root,
        };
    }
}

pub(super) fn mix_1(words: &mut [u64; 25], block: &[u8]) {
    let mut lane = [0_u32; 80];
    lane.iter_mut().zip(lanes::<4>(block)).for_each(|(slot, part)| *slot = u32::from_be_bytes(part));
    for at in 16..80 {
        lane[at] = (lane[at - 3] ^ lane[at - 8] ^ lane[at - 14] ^ lane[at - 16]).rotate_left(1);
    }
    let start = [words[0], words[1], words[2], words[3], words[4]].map(low);
    let [mut a, mut b, mut c, mut d, mut e] = start;
    for (at, lane) in lane.iter().enumerate() {
        let picked = match at / 20 {
            0 => (b & c) | (!b & d),
            2 => (b & c) | (b & d) | (c & d),
            _ => b ^ c ^ d,
        };
        let sum = a.rotate_left(5).wrapping_add(picked).wrapping_add(e);
        let sum = sum.wrapping_add(ADDED[at / 20]).wrapping_add(*lane);
        (e, d, c, b, a) = (d, c, b.rotate_left(30), a, sum);
    }
    for ((word, old), new) in words.iter_mut().zip(start).zip([a, b, c, d, e]) {
        *word = u64::from(old.wrapping_add(new));
    }
}

macro_rules! mixer {
    ($name:ident, $lane:ty, $rounds:literal, $narrow:expr, $known:expr, $turns:expr) => {
        pub(super) fn $name(words: &mut [u64; 25], block: &[u8]) {
            const WIDE: usize = size_of::<$lane>();
            let [[a0, a1, a2], [e0, e1, e2], [l0, l1, l2], [h0, h1, h2]] = $turns;
            let mut lane = [0; $rounds];
            for (slot, part) in lane.iter_mut().zip(lanes::<WIDE>(block)) {
                *slot = <$lane>::from_be_bytes(part);
            }
            for at in 16..$rounds {
                let (near, far): ($lane, $lane) = (lane[at - 15], lane[at - 2]);
                let near = near.rotate_right(l0) ^ near.rotate_right(l1) ^ (near >> l2);
                let far = far.rotate_right(h0) ^ far.rotate_right(h1) ^ (far >> h2);
                lane[at] = lane[at - 16].wrapping_add(near).wrapping_add(lane[at - 7]).wrapping_add(far);
            }
            let mut all = [0; 8];
            all.iter_mut().zip(words.iter()).for_each(|(one, word)| *one = $narrow(*word));
            let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = all;
            for (lane, cube) in lane.iter().zip(CUBES) {
                let turned = e.rotate_right(e0) ^ e.rotate_right(e1) ^ e.rotate_right(e2);
                let first = h.wrapping_add(turned).wrapping_add((e & f) ^ (!e & g));
                let first = first.wrapping_add($known(cube)).wrapping_add(*lane);
                let turned = a.rotate_right(a0) ^ a.rotate_right(a1) ^ a.rotate_right(a2);
                let second = turned.wrapping_add((a & b) ^ (a & c) ^ (b & c));
                (h, g, f, e) = (g, f, e, d.wrapping_add(first));
                (d, c, b, a) = (c, b, a, first.wrapping_add(second));
            }
            for ((word, old), new) in words.iter_mut().zip(all).zip([a, b, c, d, e, f, g, h]) {
                *word = old.wrapping_add(new).into();
            }
        }
    };
}

mixer!(
    mix_256,
    u32,
    64,
    low,
    |cube: u64| low(cube >> 32),
    [[2, 13, 22], [6, 11, 25], [7, 18, 3], [17, 19, 10]]
);
mixer!(
    mix_512,
    u64,
    80,
    |word: u64| word,
    |cube: u64| cube,
    [[28, 34, 39], [14, 18, 41], [1, 8, 7], [19, 61, 6]]
);
