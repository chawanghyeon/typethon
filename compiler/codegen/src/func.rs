use std::fmt::Write;

use mir::types::syntax::Name;
use mir::types::syntax::diagnostics::{Span, large, own_part};
use mir::types::{Hold, LocalId, Mode, Type};
use mir::{Block, Body, End, Operand, Place, StepKind};

use crate::emit::Out;
use crate::kinds::Kinds;

pub(crate) struct FuncOut<'o, 'a> {
    pub(crate) out: &'o mut Out<'a>,
    pub(crate) body: &'o Body,
    pub(crate) code: String,
    made: usize,
    places: usize,
}

const LONG: usize = 1000;

fn effort(body: &Body, is_rare: bool) -> &'static str {
    if is_rare || body.result == Type::Never {
        return " cold noinline";
    }
    if body.blocks.len() > LONG { " minsize optsize" } else { "" }
}

impl<'o, 'a> FuncOut<'o, 'a> {
    pub(crate) fn new(out: &'o mut Out<'a>, body: &'o Body) -> Self {
        Self { out, body, code: String::new(), made: 0, places: 0 }
    }

    pub(crate) fn whole(mut self, is_recursive: bool) -> String {
        let body = self.body;
        let gives = body.gives.is_some();
        let params = self.params();
        let result = if gives { "i1".to_owned() } else { self.out.kinds.answer(&body.result, body.lends) };
        let how =
            if gives { " presplitcoroutine" } else { effort(body, self.out.signature(body.id).is_rare) };
        let symbol = self.out.symbol(body.id);
        let _ = writeln!(self.code, "define internal {result} {symbol}({}){} {{", params.join(", "), how);
        if gives {
            self.frame();
        }
        self.locals();
        self.keeps_caller();
        if is_recursive && !gives {
            self.stack_check();
        }
        if self.out.unit.program.ends.early.contains(&self.body.id) {
            self.load_check();
        }
        self.code.push_str("  br label %b0\n");
        for (at, block) in body.blocks.iter().enumerate() {
            self.block(at, block);
        }
        if gives {
            self.frame_ends();
        } else {
            self.ends();
        }
        self.code.push_str("}\n");
        self.code
    }

    fn params(&self) -> Vec<String> {
        let body = self.body;
        let captured = self.out.signature(body.id).captured;
        let mut params = Vec::new();
        if body.gives.is_some() || Kinds::through_out(&body.result, body.lends) {
            params.push("ptr %out".to_owned());
        }
        for (at, local) in body.locals.iter().take(body.params.len()).enumerate() {
            let by_value = body.params[at] != Mode::Change && local.kind.is_register();
            let of = if by_value { self.out.kinds.held(&local.kind) } else { "ptr".to_owned() };
            let is_alone = at >= captured && body.params[at] == Mode::Change && local.span.in_program();
            params.push(format!("{of}{} %p{at}", if is_alone { " noalias" } else { "" }));
        }
        params
    }

    fn locals(&mut self) {
        let body = self.body;
        self.add("%raised = alloca i1");
        for (at, local) in body.locals.iter().enumerate() {
            let of =
                if local.hold == Hold::Ref { "ptr".to_owned() } else { self.out.kinds.held(&local.kind) };
            let _ = writeln!(self.code, "  %l{at} = alloca {of}");
        }
        for (at, local) in body.locals.iter().take(body.params.len()).enumerate() {
            if local.hold == Hold::Ref {
                self.add(&format!("store ptr %p{at}, ptr %l{at}"));
            } else if local.kind.is_register() {
                let of = self.out.kinds.held(&local.kind);
                self.add(&format!("store {of} %p{at}, ptr %l{at}"));
            } else {
                self.moved(&format!("%l{at}"), &format!("%p{at}"), &local.kind);
            }
        }
    }

    pub(crate) fn moved(&mut self, to: &str, from: &str, of: &Type) {
        let fields = self.out.kinds.few_fields(of);
        if !fields.is_empty() {
            let held = self.out.kinds.held(of);
            for (at, field) in fields.iter().enumerate() {
                let here = self.line(&format!("getelementptr {held}, ptr {from}, i32 0, i32 {at}"));
                let value = self.line(&format!("load {field}, ptr {here}"));
                let there = self.line(&format!("getelementptr {held}, ptr {to}, i32 0, i32 {at}"));
                self.add(&format!("store {field} {value}, ptr {there}"));
            }
            return;
        }
        let bytes = self.out.kinds.bytes(of);
        self.add(&format!("call void @llvm.memcpy.p0.p0.i64(ptr {to}, ptr {from}, i64 {bytes}, i1 false)"));
    }

    pub(crate) fn is_full(&mut self) -> String {
        self.out.declare("llvm.frameaddress.p0", "ptr @llvm.frameaddress.p0(i32)");
        let frame = self.line("call ptr @llvm.frameaddress.p0(i32 0)");
        let limit = self.line("load ptr, ptr @tt_state");
        self.line(&format!("icmp ult ptr {frame}, {limit}"))
    }

    fn stack_check(&mut self) {
        let full = self.is_full();
        self.add(&format!("br i1 {full}, label %full, label %fits\nfull:"));
        let fails = self.out.symbol(self.out.unit.program.fails.too_deep);
        self.line(&format!("call i1 {fails}()"));
        self.passed(self.out.signature(self.body.id).span);
        self.returned(true);
        self.code.push_str("fits:\n");
    }

    fn load_check(&mut self) {
        let fails = self.out.symbol(self.out.unit.program.fails.too_early);
        let early = self.line(&format!("call i1 {fails}()"));
        self.add(&format!("br i1 {early}, label %early, label %loaded\nearly:"));
        self.passed(self.out.signature(self.body.id).span);
        self.returned(true);
        self.code.push_str("loaded:\n");
    }

    pub(crate) fn line(&mut self, text: &str) -> String {
        let name = format!("%v{}", self.made);
        self.made += 1;
        let _ = writeln!(self.code, "  {name} = {text}");
        name
    }

    pub(crate) fn add(&mut self, text: &str) {
        let _ = writeln!(self.code, "  {text}");
    }

    pub(crate) fn local_kind(&self, local: LocalId) -> &'o Type {
        &self.body.locals[large(local.0)].kind
    }

    pub(crate) fn kind(&self, place: &Place) -> Type {
        self.body.kind(place, self.out.kinds.classes, &self.out.unit.program.values)
    }

    fn block(&mut self, at: usize, block: &Block) {
        let _ = writeln!(self.code, "b{at}:");
        for step in &block.steps {
            match &step.kind {
                StepKind::Set(into, value) => {
                    self.set(into, value);
                    self.made_value(into);
                }
                StepKind::Checked { op, left, right, into, failed } => {
                    self.checked(*op, (left, right), (*into, *failed));
                }
                StepKind::Drop(place) => self.dropped(place),
                StepKind::DropIf(place, flag) => {
                    let held = self.line(&format!("load i1, ptr %l{}", flag.0));
                    let name = held.trim_start_matches('%').to_owned();
                    self.add(&format!("br i1 {held}, label %d{name}, label %k{name}\nd{name}:"));
                    self.dropped(place);
                    self.add(&format!("br label %k{name}\nk{name}:"));
                }
            }
        }
        self.end(block);
    }

    fn made_value(&mut self, into: &Place) {
        let program = self.out.unit.program;
        if let Place { root: mir::Root::Global(at), path } = into
            && path.is_empty()
            && program.starts == Some(self.body.id)
            && program.values[*at].start.is_none()
        {
            self.add(&format!("store i1 true, ptr @made.{}", self.out.values[*at]));
        }
    }

    fn dropped(&mut self, place: &Place) {
        let of = self.kind(place);
        if self.out.kinds.classes.needs_drop(&of) {
            let at = self.address(place);
            let glue = self.out.glue(crate::glue::Glue::Drop, &of);
            self.add(&format!("call void {glue}(ptr {at})"));
        }
    }

    fn end(&mut self, block: &Block) {
        match &block.end {
            End::Goto(next) => self.add(&format!("br label %b{}", next.0)),
            End::Branch(test, then, other) => {
                let test = self.bits(test);
                self.add(&format!("br i1 {test}, label %b{}, label %b{}", then.0, other.0));
            }
            End::Return => self.returned(false),
            End::Resume => self.returned(true),
            End::Raise(error, unwind) => {
                self.raise(error, block.span);
                self.add(&format!("br label %b{}", unwind.0));
            }
            End::Call { .. } => self.call(block),
            End::Yield { value, next, unwind } => self.yielded(value.as_ref(), (*next, *unwind)),
            End::Never => self.code.push_str("  call void @llvm.trap()\n  unreachable\n"),
        }
    }

    fn returned(&mut self, raised: bool) {
        if self.body.gives.is_some() {
            return self.frame_answers(raised);
        }
        let (result, lends) = (&self.body.result, self.body.lends);
        let whole = self.out.kinds.answer(result, lends);
        if whole == "i1" {
            if !raised
                && Kinds::through_out(result, lends)
                && let Some(answer) = self.body.answer
            {
                self.moved("%out", &format!("%l{}", answer.0), result);
            }
            return self.add(&format!("ret i1 {raised}"));
        }
        self.add(&format!("store i1 {raised}, ptr %raised\n  br label %ends"));
    }

    fn ends(&mut self) {
        let (result, lends) = (&self.body.result, self.body.lends);
        let whole = self.out.kinds.answer(result, lends);
        if whole == "i1" {
            return;
        }
        let of = if lends { "ptr".to_owned() } else { self.out.kinds.held(result) };
        let answer = self.body.answer.map_or(0, |answer| answer.0);
        self.code.push_str("ends:\n");
        let raised = self.line("load i1, ptr %raised");
        let made = self.line(&format!("load {of}, ptr %l{answer}"));
        let marked = self.line(&format!("insertvalue {whole} undef, i1 {raised}, 0"));
        let filled = self.line(&format!("insertvalue {whole} {marked}, {of} {made}, 1"));
        self.add(&format!("ret {whole} {filled}"));
    }

    fn raise(&mut self, error: &Operand, span: Span) {
        let (Operand::Move(place) | Operand::Copy(place) | Operand::Peek(place) | Operand::Refer(place, _)) =
            error
        else {
            return;
        };
        let at = self.address(place);
        self.out.declare("tt_raise", "void @tt_raise(ptr, ptr, i64) cold");
        let is_new = u8::from(span.file != u32::MAX);
        self.add(&format!("call void @tt_raise(ptr @tt_state, ptr {at}, i64 {is_new})"));
        self.passed(span);
    }

    pub(crate) fn passed(&mut self, span: Span) {
        if span.in_program() {
            self.out.declare("tt_passed", "void @tt_passed(ptr, ptr) cold");
            let place = self.trace_place(span);
            self.add(&format!("call void @tt_passed(ptr @tt_state, ptr {place})"));
        }
    }

    pub(crate) fn trace_place(&mut self, span: Span) -> String {
        let sources = self.out.unit.sources;
        let (path, line) = sources.place(span);
        let name: Name = self.out.signature(self.body.id).name.clone();
        let name = own_part(&name);
        let (file, func) = (self.out.texts.name(path), self.out.texts.name(name));
        let place = format!("@\"place.{}.{}\"", self.out.signature(self.body.id).symbol, self.places);
        self.places += 1;
        let _ = writeln!(
            self.out.constants,
            "{place} = private unnamed_addr constant {{ ptr, i64, ptr, i64, i64 }} {{ ptr {file}, i64 {}, ptr {func}, i64 {}, i64 {} }}",
            path.len(),
            name.len(),
            line
        );
        place
    }
}
