use mir::types::Type;

use crate::func::FuncOut;

const NONE: u8 = 0;
const FIRST: u8 = 1;
const BOTH: u8 = 2;
const WHOLE: u8 = 3;
const TEXT_NEXT: u8 = 4;

pub(crate) fn ranked(of: &Type) -> u8 {
    match of {
        Type::Int | Type::Float | Type::Bool => WHOLE,
        Type::Str => FIRST,
        Type::Tuple(all) => match all.iter().map(ranked).collect::<Vec<_>>()[..] {
            [WHOLE] | [WHOLE, WHOLE] => BOTH,
            [WHOLE, FIRST, ..] => TEXT_NEXT,
            [first, ..] => first.min(FIRST),
            [] => NONE,
        },
        _ => NONE,
    }
}

impl FuncOut<'_, '_> {
    pub(crate) fn told_of_order(
        &mut self,
        name: &str,
        of: &Type,
        place: &str,
        word: Option<&&str>,
    ) -> Option<(Type, String)> {
        match name {
            "raw_nan" => Some((Type::Bool, self.holds_nan(of, place))),
            "raw_rank" => Some((Type::Int, self.rank(of, place, word?))),
            _ => None,
        }
    }

    fn item_in(&mut self, of: &Type, place: &str, at: usize) -> String {
        let held = self.out.kinds.held(of);
        self.line(&format!("getelementptr {held}, ptr {place}, i32 0, i32 {at}"))
    }

    fn rank(&mut self, of: &Type, place: &str, word: &str) -> String {
        match of {
            Type::Tuple(all) if ranked(of) != NONE => {
                let first = self.item_in(of, place, 0);
                match all.get(1) {
                    Some(next) if ranked(&all[0]) == WHOLE && ranked(next) != NONE => {
                        let next_place = self.item_in(of, place, 1);
                        let is_later = self.line(&format!("icmp ne i64 {word}, 0"));
                        let skipped = self.line(&format!("zext i1 {is_later} to i64"));
                        let inner = self.line(&format!("sub i64 {word}, {skipped}"));
                        let (one, other) =
                            (self.rank(&all[0], &first, "0"), self.rank(next, &next_place, &inner));
                        let is_first = self.line(&format!("icmp eq i64 {word}, 0"));
                        self.line(&format!("select i1 {is_first}, i64 {one}, i64 {other}"))
                    }
                    _ => self.rank(&all[0], &first, word),
                }
            }
            Type::Int => self.line(&format!("load i64, ptr {place}")),
            Type::Bool => {
                let held = self.out.kinds.held(of);
                let bit = self.line(&format!("load {held}, ptr {place}"));
                self.line(&format!("zext {held} {bit} to i64"))
            }
            Type::Float => {
                let bits = self.line(&format!("load i64, ptr {place}"));
                let turned = self.line(&format!("sub i64 {}, {bits}", i64::MIN));
                let is_below = self.line(&format!("icmp slt i64 {bits}, 0"));
                self.line(&format!("select i1 {is_below}, i64 {turned}, i64 {bits}"))
            }
            Type::Str => {
                self.out.declare("tt_text_rank", "i64 @tt_text_rank(ptr, i64, i64) memory(argmem: read)");
                let text = self.line(&format!("load {{ ptr, i64 }}, ptr {place}"));
                let (start, long) = self.text_parts(&text);
                self.line(&format!("call i64 @tt_text_rank(ptr {start}, i64 {long}, i64 {word})"))
            }
            _ => "0".to_owned(),
        }
    }

    fn holds_nan(&mut self, of: &Type, place: &str) -> String {
        match of {
            Type::Float => {
                let value = self.line(&format!("load double, ptr {place}"));
                self.line(&format!("fcmp uno double {value}, {value}"))
            }
            Type::Tuple(all) => {
                let mut found = "false".to_owned();
                for (at, one) in all.iter().enumerate() {
                    let inside = self.item_in(of, place, at);
                    let more = self.holds_nan(one, &inside);
                    found = self.line(&format!("or i1 {found}, {more}"));
                }
                found
            }
            _ => "false".to_owned(),
        }
    }
}
