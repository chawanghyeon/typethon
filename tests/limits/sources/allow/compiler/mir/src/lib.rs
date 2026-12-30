#![allow(dead_code)]

#[expect(unused)]
fn one() {}

#[cfg_attr(unix, allow(unused))]
fn two() {}

#[inline]
fn three() {}
