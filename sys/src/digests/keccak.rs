use super::lanes;
use super::tables::ROUNDS;

const FROM: [usize; 25] =
    [0, 6, 12, 18, 24, 3, 9, 10, 16, 22, 1, 7, 13, 19, 20, 4, 5, 11, 17, 23, 2, 8, 14, 15, 21];
const TURNS: [u32; 25] =
    [0, 44, 43, 21, 14, 28, 20, 3, 45, 61, 1, 6, 25, 8, 18, 27, 36, 10, 15, 56, 62, 55, 39, 41, 2];

pub(super) fn mix(words: &mut [u64; 25], block: &[u8]) {
    words.iter_mut().zip(lanes::<8>(block)).for_each(|(word, lane)| *word ^= u64::from_le_bytes(lane));
    stir(words);
}

fn spot<const AT: usize>(words: &[u64; 25], sums: &[u64; 5]) -> u64 {
    let from = const { FROM[AT] };
    (words[from] ^ sums[from % 5]).rotate_left(const { TURNS[AT] })
}

macro_rules! row {
    ($words:ident, $sums:ident, $fresh:ident, $a:literal, $b:literal, $c:literal, $d:literal, $e:literal) => {
        let (a, b) = (spot::<$a>($words, &$sums), spot::<$b>($words, &$sums));
        let (c, d) = (spot::<$c>($words, &$sums), spot::<$d>($words, &$sums));
        let e = spot::<$e>($words, &$sums);
        $fresh[$a] = a ^ (!b & c);
        $fresh[$b] = b ^ (!c & d);
        $fresh[$c] = c ^ (!d & e);
        $fresh[$d] = d ^ (!e & a);
        $fresh[$e] = e ^ (!a & b);
    };
}

pub(super) fn stir(words: &mut [u64; 25]) {
    for round in ROUNDS {
        let column = |at: usize| words[at] ^ words[at + 5] ^ words[at + 10] ^ words[at + 15] ^ words[at + 20];
        let whole = [column(0), column(1), column(2), column(3), column(4)];
        let side = |before: usize, after: usize| whole[before] ^ whole[after].rotate_left(1);
        let sums = [side(4, 1), side(0, 2), side(1, 3), side(2, 4), side(3, 0)];
        let mut fresh = [0; 25];
        row!(words, sums, fresh, 0, 1, 2, 3, 4);
        row!(words, sums, fresh, 5, 6, 7, 8, 9);
        row!(words, sums, fresh, 10, 11, 12, 13, 14);
        row!(words, sums, fresh, 15, 16, 17, 18, 19);
        row!(words, sums, fresh, 20, 21, 22, 23, 24);
        fresh[0] ^= round;
        *words = fresh;
    }
}
