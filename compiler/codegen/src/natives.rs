use crate::ranks::ranked;
use mir::Operand;
use mir::types::{FuncId, Mode, Signature, Type};

use crate::emit::Out;
use crate::func::FuncOut;
use crate::glue::Glue;

const INLINE: [(&str, &str); 22] = [
    ("same_text", "call i1 @same_text({ ptr, i64 } {0}, { ptr, i64 } {1})"),
    ("text_order", "call i64 @text_order({ ptr, i64 } {0}, { ptr, i64 } {1})"),
    ("raw_floor", "call double @llvm.floor.f64(double {0})"),
    ("raw_rint", "call double @llvm.rint.f64(double {0})"),
    ("raw_trunc", "call double @llvm.trunc.f64(double {0})"),
    ("raw_abs", "call double @llvm.fabs.f64(double {0})"),
    ("raw_pow", "call double @llvm.pow.f64(double {0}, double {1})"),
    ("raw_sqrt", "call double @llvm.sqrt.f64(double {0})"),
    ("raw_copysign", "call double @llvm.copysign.f64(double {0}, double {1})"),
    ("raw_remainder", "frem double {0}, {1}"),
    ("raw_whole", "fptosi double {0} to i64"),
    ("raw_shift_left", "shl i64 {0}, {1}"),
    ("raw_shift_right", "ashr i64 {0}, {1}"),
    ("raw_wrap_add", "add i64 {0}, {1}"),
    ("raw_wrap_mul", "mul i64 {0}, {1}"),
    ("raw_unsigned_div", "udiv i64 {0}, {1}"),
    ("raw_unsigned_mod", "urem i64 {0}, {1}"),
    ("raw_mix", "mul i64 {0}, -7046029254386353131"),
    ("raw_bits", "bitcast double {0} to i64"),
    ("raw_float", "bitcast i64 {0} to double"),
    ("raw_interrupted", "load volatile i1, ptr getelementptr (i8, ptr @tt_state, i64 1648)"),
    ("raw_text_bytes", "extractvalue { ptr, i64 } {0}, 1"),
];

const FRAMES: [&str; 6] =
    ["raw_given", "raw_has_given", "raw_has_answer", "raw_answer", "raw_finish", "raw_end"];

const HEADER: usize = 16;

pub(crate) enum Native {
    Inline(&'static str),
    Raw,
    Called { name: String, raises: bool },
}

impl Out<'_> {
    pub(crate) fn native(&mut self, id: FuncId) -> Native {
        let signature = self.signature(id);
        if let Some((_, line)) = INLINE.iter().find(|(name, _)| *name == &*signature.name) {
            return Native::Inline(line);
        }
        if signature.name.starts_with("raw_") {
            return Native::Raw;
        }
        let name = format!("tt_{}", signature.name);
        let mut wanted = vec!["ptr".to_owned()];
        for param in &signature.params {
            match param.kind {
                _ if param.mode == Mode::Change => wanted.push("ptr".to_owned()),
                Type::Str => wanted.extend(["ptr", "i64"].map(str::to_owned)),
                Type::Bool => wanted.push("i1 zeroext".to_owned()),
                _ => wanted.push(self.kinds.held(&param.kind)),
            }
        }
        let raises = signature.result == Type::None;
        let held = self.kinds.held(&signature.result);
        let result = if held == "i1" { "zeroext i1".to_owned() } else { held };
        self.declared.insert(name.clone(), format!("declare {result} @{name}({})\n", wanted.join(", ")));
        Native::Called { name, raises }
    }
}

impl FuncOut<'_, '_> {
    pub(crate) fn raw(&mut self, signature: &Signature, args: &[Operand], answer: Option<&str>) {
        let numbers = if &*signature.name == "raw_put" { &args[..2] } else { args };
        let given: Vec<String> = numbers.iter().map(|arg| self.bits(arg)).collect();
        let given: Vec<&str> = given.iter().map(String::as_str).collect();
        if let Some(name) = signature.name.strip_prefix("raw_text_") {
            return self.raw_text(name, &given, answer);
        }
        let of = signature.params.iter().find_map(|param| match &param.kind {
            Type::Raw(of) => Some((**of).clone()),
            _ => None,
        });
        if &*signature.name == "raw_is" {
            let is_same = self.is_same(&signature.params[0].kind, &given);
            return self.answered(&Type::Bool, answer, &is_same);
        }
        let of = of.unwrap_or_else(|| match &signature.result {
            Type::Raw(of) => (**of).clone(),
            other => other.clone(),
        });
        if let ("raw_own", [at]) = (&*signature.name, given.as_slice()) {
            return self.owned(at, &of);
        }
        if let Some(how) = signature.name.strip_prefix("raw_").filter(|_| FRAMES.contains(&&*signature.name))
        {
            return self.raw_frame((how, &of), &given, &signature.result, answer);
        }
        self.raw_memory((&signature.name, &of), &given, args.get(2), answer);
    }

    fn is_same(&mut self, of: &Type, given: &[&str]) -> String {
        let [left, right] = given else {
            return "false".to_owned();
        };
        if !matches!(of, Type::Class(id, _) if self.out.kinds.classes[*id].is_open) {
            return self.line(&format!("icmp eq ptr {left}, {right}"));
        }
        let [left, right] = [left, right].map(|side| {
            let at = self.line(&format!("getelementptr ptr, ptr {side}, i64 1"));
            self.line(&format!("load ptr, ptr {at}"))
        });
        self.line(&format!("icmp eq ptr {left}, {right}"))
    }

    fn raw_memory(
        &mut self,
        (name, of): (&str, &Type),
        given: &[&str],
        value: Option<&Operand>,
        answer: Option<&str>,
    ) {
        let raw = Type::Raw(of.clone().into());
        if let Some((kind, made)) = self.known(name, of).or_else(|| self.worked_out(name, of, given)) {
            return self.answered(&kind, answer, &made);
        }
        match (name, given) {
            ("raw_half_put", [items, at, value]) => {
                let place = self.line(&format!("getelementptr i32, ptr {items}, i64 {at}"));
                let half = self.line(&format!("trunc i64 {value} to i32"));
                self.add(&format!("store i32 {half}, ptr {place}"));
            }
            ("raw_spot", [at]) => self.answered(&raw, answer, at),
            ("raw_free", [items]) => self.add(&format!("call void @give(ptr {items})")),
            ("raw_move", [items, to, from, count]) => self.shifted(of, (items, to), (items, from), count),
            ("raw_send", [into, to, items, from, count]) => {
                self.shifted(of, (into, to), (items, from), count)
            }
            (_, [items, at, ..]) => {
                let place = self.item_at(of, items, at);
                if let Some((kind, made)) = self.told_of_order(name, of, &place, given.get(2)) {
                    return self.answered(&kind, answer, &made);
                }
                self.raw_item(name, of, (&place, value), answer);
            }
            _ => {}
        }
    }

    fn worked_out(&mut self, name: &str, of: &Type, given: &[&str]) -> Option<(Type, String)> {
        let raw = Type::Raw(of.clone().into());
        let bytes = self.out.kinds.bytes(of);
        Some(match (name, given) {
            ("raw_new", [count]) => {
                let call = format!("call ptr @tt_alloc_many(ptr @tt_state, i64 {count}, i64 {bytes})");
                (raw, self.line(&call))
            }
            ("raw_grown", [items, count]) => {
                let call =
                    format!("call ptr @tt_grown(ptr @tt_state, ptr {items}, i64 {count}, i64 {bytes})");
                (raw, self.line(&call))
            }
            ("raw_half", [items, at]) => {
                let place = self.line(&format!("getelementptr i32, ptr {items}, i64 {at}"));
                let half = self.line(&format!("load i32, ptr {place}"));
                (Type::Int, self.line(&format!("sext i32 {half} to i64")))
            }
            _ => return None,
        })
    }

    fn known(&self, name: &str, of: &Type) -> Option<(Type, String)> {
        let raw = Type::Raw(of.clone().into());
        Some(match name {
            "raw_slot" => (raw, "@thrown".to_owned()),
            "raw_none" => (raw, "null".to_owned()),
            "raw_ranked" => (Type::Int, ranked(of).to_string()),
            _ => return None,
        })
    }

    fn item_at(&mut self, of: &Type, items: &str, at: &str) -> String {
        let held = self.out.kinds.held(of);
        self.line(&format!("getelementptr {held}, ptr {items}, i64 {at}"))
    }

    fn shifted(&mut self, of: &Type, to: (&str, &str), from: (&str, &str), count: &str) {
        let (to, from) = (self.item_at(of, to.0, to.1), self.item_at(of, from.0, from.1));
        let size = self.line(&format!("mul i64 {count}, {}", self.out.kinds.bytes(of)));
        self.add(&format!("call void @llvm.memmove.p0.p0.i64(ptr {to}, ptr {from}, i64 {size}, i1 false)"));
    }

    fn raw_item(
        &mut self,
        name: &str,
        of: &Type,
        (place, value): (&str, Option<&Operand>),
        answer: Option<&str>,
    ) {
        match (name, answer, value) {
            ("raw_put", _, Some(value)) => self.put(value, place, of),
            ("raw_take", Some(answer), _) => self.moved(answer, place, of),
            ("raw_at", Some(answer), _) => self.add(&format!("store ptr {place}, ptr {answer}")),
            ("raw_drop", ..) if self.out.kinds.classes.needs_drop(of) => {
                let glue = self.out.glue(Glue::Drop, of);
                self.add(&format!("call void {glue}(ptr {place})"));
            }
            _ => {}
        }
    }

    fn block_of(&mut self, text: &str) -> String {
        self.line(&format!("extractvalue {{ ptr, i64 }} {text}, 0"))
    }

    fn text_place(&mut self, text: &str, at: &str) -> String {
        let block = self.block_of(text);
        let from = self.line(&format!("add i64 {at}, {HEADER}"));
        self.line(&format!("getelementptr i8, ptr {block}, i64 {from}"))
    }

    fn raw_text(&mut self, name: &str, given: &[&str], answer: Option<&str>) {
        match (name, given) {
            ("letters", [text]) => {
                let block = self.block_of(text);
                let at = self.line(&format!("getelementptr i64, ptr {block}, i64 1"));
                let made = self.line(&format!("load i64, ptr {at}"));
                self.answered(&Type::Int, answer, &made);
            }
            ("byte", [text, at]) => {
                let place = self.text_place(text, at);
                let byte = self.line(&format!("load i8, ptr {place}"));
                let made = self.line(&format!("zext i8 {byte} to i64"));
                self.answered(&Type::Int, answer, &made);
            }
            ("letter", [byte]) => {
                self.out.declared.insert(
                    "tt_letters".into(),
                    "@tt_letters = external constant [128 x [3 x i64]]\n".into(),
                );
                let at = self.line(&format!("getelementptr [3 x i64], ptr @tt_letters, i64 {byte}"));
                let made =
                    self.line(&format!("insertvalue {{ ptr, i64 }} {{ ptr undef, i64 1 }}, ptr {at}, 0"));
                self.answered(&Type::Str, answer, &made);
            }
            ("new", [room]) => {
                let size = self.line(&format!("add i64 {room}, {HEADER}"));
                let block = self.line(&format!("call ptr @take(i64 {size})"));
                self.add(&format!("store {{ i64, i64 }} {{ i64 1, i64 0 }}, ptr {block}"));
                let made =
                    self.line(&format!("insertvalue {{ ptr, i64 }} {{ ptr undef, i64 0 }}, ptr {block}, 0"));
                self.answered(&Type::Str, answer, &made);
            }
            ("put", [text, at, byte]) => {
                let place = self.text_place(text, at);
                let byte = self.line(&format!("trunc i64 {byte} to i8"));
                self.add(&format!("store i8 {byte}, ptr {place}"));
            }
            ("fill", [into, at, from, start, size]) => {
                let (to, from) = (self.text_place(into, at), self.text_place(from, start));
                self.add(&format!("call void @copy_text(ptr {to}, ptr {from}, i64 {size})"));
            }
            ("part" | "end", [text, size, letters @ ..]) => {
                let block = self.block_of(text);
                if let Some(letters) = letters.first() {
                    let at = self.line(&format!("getelementptr i64, ptr {block}, i64 1"));
                    self.add(&format!("store i64 {letters}, ptr {at}"));
                }
                self.add(&format!("call void @keep_text(ptr {block})"));
                let made = self.line(&format!("insertvalue {{ ptr, i64 }} {text}, i64 {size}, 1"));
                self.answered(&Type::Str, answer, &made);
            }
            _ => {}
        }
    }
}
