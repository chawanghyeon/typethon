use super::lanes;
use super::sha::low;
use super::tables::ROOTS;

const ORDERS: [[usize; 16]; 10] = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15],
    [14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3],
    [11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4],
    [7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8],
    [9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13],
    [2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9],
    [12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11],
    [13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10],
    [6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5],
    [10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0],
];
const SPOTS: [[usize; 4]; 8] = [
    [0, 4, 8, 12],
    [1, 5, 9, 13],
    [2, 6, 10, 14],
    [3, 7, 11, 15],
    [0, 5, 10, 15],
    [1, 6, 11, 12],
    [2, 7, 8, 13],
    [3, 4, 9, 14],
];

fn root(at: usize, is_narrow: bool) -> u64 {
    if is_narrow { ROOTS[at] >> 32 } else { ROOTS[at] }
}

pub(super) fn start(words: &mut [u64; 25], is_narrow: bool, seed: &[u8]) {
    for (at, word) in words.iter_mut().take(8).enumerate() {
        let known = if is_narrow {
            lanes::<4>(seed).nth(at).map_or(0, |lane| u64::from(u32::from_le_bytes(lane)))
        } else {
            lanes::<8>(seed).nth(at).map_or(0, u64::from_le_bytes)
        };
        *word = root(at, is_narrow) ^ known;
    }
}

macro_rules! mixer {
    ($name:ident, $lane:ty, $rounds:literal, $narrow:expr, $is_narrow:literal, $turns:expr) => {
        pub(super) fn $name(words: &mut [u64; 25], block: &[u8], total: u64, is_last: bool) {
            const WIDE: usize = size_of::<$lane>();
            let [t0, t1, t2, t3] = $turns;
            let mut lane = [0; 16];
            for (slot, part) in lane.iter_mut().zip(lanes::<WIDE>(block)) {
                *slot = <$lane>::from_le_bytes(part);
            }
            let mut all = [0; 16];
            for at in 0..8 {
                all[at] = $narrow(words[at]);
                all[at + 8] = $narrow(root(at, $is_narrow));
            }
            all[12] ^= $narrow(total);
            all[13] ^= if $is_narrow { $narrow(total >> 32) } else { 0 };
            all[14] = if is_last { !all[14] } else { all[14] };
            for round in 0..$rounds {
                let order = &ORDERS[round % 10];
                for (at, [a, b, c, d]) in SPOTS.into_iter().enumerate() {
                    all[a] = all[a].wrapping_add(all[b]).wrapping_add(lane[order[2 * at]]);
                    all[d] = (all[d] ^ all[a]).rotate_right(t0);
                    all[c] = all[c].wrapping_add(all[d]);
                    all[b] = (all[b] ^ all[c]).rotate_right(t1);
                    all[a] = all[a].wrapping_add(all[b]).wrapping_add(lane[order[2 * at + 1]]);
                    all[d] = (all[d] ^ all[a]).rotate_right(t2);
                    all[c] = all[c].wrapping_add(all[d]);
                    all[b] = (all[b] ^ all[c]).rotate_right(t3);
                }
            }
            for at in 0..8 {
                words[at] ^= <u64>::from(all[at] ^ all[at + 8]);
            }
        }
    };
}

mixer!(mix_b, u64, 12, |word: u64| word, false, [32, 24, 16, 63]);
mixer!(mix_s, u32, 10, low, true, [16, 12, 8, 7]);
