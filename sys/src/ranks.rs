use crate::state::State;

type Rank = (i64, i64);

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_text_rank(start: *const u8, long: usize, word: usize) -> i64 {
    const SIZE: usize = 8;
    let end = long.min(word * SIZE + SIZE);
    let missing = (word * SIZE + SIZE - end).min(SIZE);
    let last = start.wrapping_add(end).wrapping_sub(SIZE).cast::<[u8; SIZE]>();
    let whole = u64::from_be_bytes(unsafe { last.read_unaligned() });
    let shift = u32::try_from(missing * SIZE).unwrap_or(u64::BITS);
    whole.checked_shl(shift).unwrap_or(0).cast_signed() ^ i64::MIN
}

#[derive(Clone, Copy)]
struct Digit {
    bits: u32,
    shift: u32,
    turned: i64,
}

impl Digit {
    fn all(bits: u32, turned: i64) -> impl Iterator<Item = Self> {
        (0..i64::BITS.div_ceil(bits)).map(move |at| Self { bits, shift: at * bits, turned })
    }

    #[inline]
    fn of(self, rank: &Rank) -> usize {
        let low = (rank.0 ^ self.turned).cast_unsigned() >> self.shift;
        usize::try_from(low & ((1 << self.bits) - 1)).unwrap_or(0)
    }
}

fn counted(ranks: &[Rank], bits: u32, turned: i64) -> Vec<(Digit, Vec<usize>)> {
    let mut counts: Vec<_> = Digit::all(bits, turned).map(|digit| (digit, vec![0; 1 << bits])).collect();
    for part in ranks.chunks(256) {
        for (digit, counts) in &mut counts {
            for rank in part {
                counts[digit.of(rank)] += 1;
            }
        }
    }
    counts
}

fn arrange(from: &[Rank], to: &mut [Rank], starts: &mut [usize], digit: Digit) {
    let mut before = 0;
    for start in &mut *starts {
        before += std::mem::replace(start, before);
    }
    for rank in from {
        let start = &mut starts[digit.of(rank)];
        to[*start] = *rank;
        *start += 1;
    }
}

fn spread(ranks: &mut [Rank], turned: i64) -> bool {
    const FEW: usize = 64;
    const MANY: usize = 1 << 15;
    if ranks.len() < FEW {
        return false;
    }
    let mut passes = counted(ranks, if ranks.len() < MANY { 8 } else { 11 }, turned);
    passes.retain(|(digit, counts)| counts[digit.of(&ranks[0])] != ranks.len());
    if ranks.len() >> (passes.len() + 4) == 0 {
        return false;
    }
    let mut spare = ranks.to_vec();
    for (turn, (digit, counts)) in passes.iter_mut().enumerate() {
        let (from, to) =
            if turn % 2 == 0 { (&mut *ranks, &mut spare[..]) } else { (&mut spare[..], &mut *ranks) };
        arrange(from, to, counts, *digit);
    }
    if passes.len() % 2 == 1 {
        ranks.copy_from_slice(&spare);
    }
    true
}

fn sorted(ranks: &mut [Rank], turned: i64) {
    if !ranks.is_sorted_by_key(|rank| rank.0 ^ turned) && !spread(ranks, turned ^ i64::MIN) {
        ranks.sort_by_key(|rank| rank.0 ^ turned);
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sort_ranks(_: &mut State, ranks: *mut Rank, count: i64, reverse: bool) -> bool {
    let count = usize::try_from(count).unwrap_or(0);
    if count > 1 {
        let ranks = unsafe { std::slice::from_raw_parts_mut(ranks, count) };
        sorted(ranks, if reverse { -1 } else { 0 });
    }
    false
}
