use std::arch::aarch64::{
    vaddq_u32, vld1q_u8, vld1q_u32, vreinterpretq_u32_u8, vrev32q_u8, vsha256h2q_u32, vsha256hq_u32,
    vsha256su0q_u32, vsha256su1q_u32, vst1q_u32,
};
use std::arch::is_aarch64_feature_detected;

use super::sha::low;
use super::tables::CUBES;

const HALVES: [u32; 64] = {
    let mut all = [0; 64];
    let mut at = 0;
    while at < 64 {
        let [a, b, c, d, ..] = CUBES[at].to_be_bytes();
        all[at] = u32::from_be_bytes([a, b, c, d]);
        at += 1;
    }
    all
};

pub(super) fn mix_256(words: &mut [u64; 25], block: &[u8]) -> bool {
    let is_known = is_aarch64_feature_detected!("sha2") && block.len() == 64;
    if is_known {
        unsafe { mixed(words, block) }
    }
    is_known
}

#[target_feature(enable = "sha2")]
unsafe fn mixed(words: &mut [u64; 25], block: &[u8]) {
    let mut held = [0; 8];
    held.iter_mut().zip(words.iter()).for_each(|(one, word)| *one = low(*word));
    unsafe {
        let (front, back) = (vld1q_u32(held.as_ptr()), vld1q_u32(held.as_ptr().add(4)));
        let (mut first, mut second) = (front, back);
        let lane = |at: usize| vreinterpretq_u32_u8(vrev32q_u8(vld1q_u8(block.as_ptr().add(16 * at))));
        let mut lanes = [lane(0), lane(1), lane(2), lane(3)];
        for four in HALVES.chunks_exact(4) {
            let sum = vaddq_u32(lanes[0], vld1q_u32(four.as_ptr()));
            let before = first;
            first = vsha256hq_u32(first, second, sum);
            second = vsha256h2q_u32(second, before, sum);
            let next = vsha256su1q_u32(vsha256su0q_u32(lanes[0], lanes[1]), lanes[2], lanes[3]);
            lanes = [lanes[1], lanes[2], lanes[3], next];
        }
        vst1q_u32(held.as_mut_ptr(), vaddq_u32(first, front));
        vst1q_u32(held.as_mut_ptr().add(4), vaddq_u32(second, back));
    }
    words.iter_mut().zip(held).for_each(|(word, one)| *word = u64::from(one));
}
