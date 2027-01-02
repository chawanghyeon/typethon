use super::lanes;
use super::sha::low;
use super::tables::SINES;

const TURNS: [[u32; 4]; 4] = [[7, 12, 17, 22], [5, 9, 14, 20], [4, 11, 16, 23], [6, 10, 15, 21]];

fn quarter<const PART: usize>(all: [u32; 4], lane: &[u32; 16]) -> [u32; 4] {
    let [mut a, mut b, mut c, mut d] = all;
    for at in 0..4 {
        for (step, turn) in TURNS[PART].into_iter().enumerate() {
            let at = 16 * PART + 4 * at + step;
            let (picked, from) = match PART {
                0 => (d ^ (b & (c ^ d)), at),
                1 => ((d & b).wrapping_add(!d & c), 5 * at + 1),
                2 => (b ^ c ^ d, 3 * at + 5),
                _ => (c ^ (b | !d), 7 * at),
            };
            let sum = a.wrapping_add(lane[from % 16]).wrapping_add(SINES[at]).wrapping_add(picked);
            (a, d, c, b) = (d, c, b, b.wrapping_add(sum.rotate_left(turn)));
        }
    }
    [a, b, c, d]
}

pub(super) fn mix(words: &mut [u64; 25], block: &[u8]) {
    let mut lane = [0; 16];
    lane.iter_mut().zip(lanes::<4>(block)).for_each(|(slot, part)| *slot = u32::from_le_bytes(part));
    let start = [words[0], words[1], words[2], words[3]].map(low);
    let all = quarter::<1>(quarter::<0>(start, &lane), &lane);
    let all = quarter::<3>(quarter::<2>(all, &lane), &lane);
    for ((word, old), new) in words.iter_mut().zip(start).zip(all) {
        *word = u64::from(old.wrapping_add(new));
    }
}
