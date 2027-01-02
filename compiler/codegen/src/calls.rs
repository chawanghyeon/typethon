use mir::types::{FuncId, Mode, Signature, Type, natives};
use mir::{Block, Callee, End, Operand, Place};

use crate::callers;
use crate::func::FuncOut;
use crate::glue::SLOTS;
use crate::kinds::{Kinds, PAIR};
use crate::natives::Native;

impl FuncOut<'_, '_> {
    pub(crate) fn call(&mut self, block: &Block) {
        let End::Call { callee, args, into, next, unwind } = &block.end else {
            return;
        };
        let (Callee::Direct(func) | Callee::Virtual(func)) = *callee;
        if !self.out.has_body(func) {
            return self.native(func, args, into.as_ref(), block);
        }
        let signature = self.out.signature(func);
        let (target, given) = match callee {
            Callee::Direct(_) => (self.out.symbol(func), self.given(signature, args)),
            Callee::Virtual(_) => self.dispatched(func, signature, args),
        };
        let whole = self.out.kinds.answer(&signature.result, signature.lends);
        let mut all = given;
        if Kinds::through_out(&signature.result, signature.lends)
            && let Some(into) = into
        {
            let at = self.address(into);
            all.insert(0, format!("ptr {at}"));
        }
        self.tells_caller(*callee, block);
        let made = self.line(&format!("call {whole} {target}({})", all.join(", ")));
        self.forgets_caller(*callee);
        if signature.result == Type::Never {
            self.passed(block.span);
            return self.add(&format!("br label %b{}", unwind.0));
        }
        if whole == "i1" {
            return self.guard(&made, block, (next.0, unwind.0));
        }
        let raised = self.line(&format!("extractvalue {whole} {made}, 0"));
        let value = self.line(&format!("extractvalue {whole} {made}, 1"));
        if let Some(into) = into {
            let of = if signature.lends { "ptr".to_owned() } else { self.out.kinds.held(&signature.result) };
            let at = self.address(into);
            self.add(&format!("store {of} {value}, ptr {at}"));
        }
        self.guard(&raised, block, (next.0, unwind.0));
    }

    fn guard(&mut self, raised: &str, block: &Block, (next, unwind): (u32, u32)) {
        let at = raised.trim_start_matches('%').to_owned();
        self.add(&format!("br i1 {raised}, label %x{at}, label %b{next}, !prof !0\nx{at}:"));
        self.passed(block.span);
        self.add(&format!("br label %b{unwind}"));
    }

    fn given(&mut self, signature: &Signature, args: &[Operand]) -> Vec<String> {
        let mut given = Vec::new();
        for (arg, param) in args.iter().zip(&signature.params) {
            let by_value = param.mode != Mode::Change && param.kind.is_register();
            given.push(match arg {
                Operand::Move(place) if !by_value => {
                    let at = self.address(place);
                    format!("ptr {at}")
                }
                _ => {
                    let of = if by_value { self.out.kinds.held(&param.kind) } else { "ptr".to_owned() };
                    let made = self.bits(arg);
                    format!("{of} {made}")
                }
            });
        }
        given
    }

    fn dispatched(&mut self, func: FuncId, signature: &Signature, args: &[Operand]) -> (String, Vec<String>) {
        let mut given = self.given(signature, args);
        let own = given.first().map_or("null", |own| own.trim_start_matches("ptr ")).to_owned();
        let info = self.line(&format!("load ptr, ptr {own}"));
        let data = self.line(&format!("getelementptr {PAIR}, ptr {own}, i32 0, i32 1"));
        let data = self.line(&format!("load ptr, ptr {data}"));
        if let Some(first) = given.first_mut() {
            *first = format!("ptr {data}");
        }
        let at = SLOTS + self.out.kinds.tables.slot(self.out.kinds.classes, func);
        let slot = self.line(&format!("getelementptr ptr, ptr {info}, i64 {at}"));
        (self.line(&format!("load ptr, ptr {slot}")), given)
    }

    fn native(&mut self, func: FuncId, args: &[Operand], into: Option<&Place>, block: &Block) {
        let End::Call { next, unwind, .. } = &block.end else {
            return;
        };
        let signature = self.out.signature(func);
        let answer = into.map(|into| self.address(into));
        match self.out.native(func) {
            Native::Inline(line) => {
                let made = self.inlined(line, args);
                self.answered(&signature.result, answer.as_deref(), &made);
            }
            Native::Raw if matches!(&*signature.name, natives::STEP | natives::THROW) => {
                let frame = args.first().map(|frame| self.bits(frame)).unwrap_or_default();
                if &*signature.name == natives::THROW {
                    self.closes_frame(&frame);
                }
                let (more, raised) = self.step_frame(&frame, *unwind);
                self.answered(&signature.result, answer.as_deref(), &more);
                return self.guard(&raised, block, (next.0, unwind.0));
            }
            Native::Raw => self.raw_or_caller(signature, args, answer.as_deref()),
            Native::Called { name, raises } => {
                let given = self.sent(args, signature);
                let of = self.out.kinds.held(&signature.result);
                let wide = if of == "i1" { "zeroext i1" } else { &of };
                let made = self.line(&format!("call {wide} @{name}({given})"));
                if raises {
                    return self.guard(&made, block, (next.0, unwind.0));
                }
                self.answered(&signature.result, answer.as_deref(), &made);
            }
        }
        self.add(&format!("br label %b{}", next.0));
    }

    fn raw_or_caller(&mut self, signature: &Signature, args: &[Operand], answer: Option<&str>) {
        match callers::saved(&signature.name) {
            Some(saved) => self.answered(&signature.result, answer, saved),
            None => self.raw(signature, args, answer),
        }
    }

    fn inlined(&mut self, line: &str, args: &[Operand]) -> String {
        let mut whole = line.to_owned();
        for (at, arg) in args.iter().enumerate() {
            let made = self.bits(arg);
            whole = whole.replace(&format!("{{{at}}}"), &made);
        }
        self.line(&whole)
    }

    pub(crate) fn answered(&mut self, of: &Type, into: Option<&str>, made: &str) {
        if let Some(into) = into {
            let held = self.out.kinds.held(of);
            self.add(&format!("store {held} {made}, ptr {into}"));
        }
    }

    fn sent(&mut self, args: &[Operand], to: &Signature) -> String {
        let mut given = vec!["ptr @tt_state".to_owned()];
        for (arg, param) in args.iter().zip(&to.params) {
            let of = self.of(arg);
            let made = self.bits(arg);
            if param.mode == Mode::Change {
                given.push(format!("ptr {made}"));
            } else if of == Type::Str {
                let (start, long) = self.text_parts(&made);
                given.extend([format!("ptr {start}"), format!("i64 {long}")]);
            } else {
                let wide = if of == Type::Bool { " zeroext" } else { "" };
                given.push(format!("{}{wide} {made}", self.out.kinds.held(&of)));
            }
        }
        given.join(", ")
    }

    pub(crate) fn text_parts(&mut self, made: &str) -> (String, String) {
        let block = self.line(&format!("extractvalue {{ ptr, i64 }} {made}, 0"));
        let start = self.line(&format!("getelementptr i8, ptr {block}, i64 16"));
        (start, self.line(&format!("extractvalue {{ ptr, i64 }} {made}, 1")))
    }
}
