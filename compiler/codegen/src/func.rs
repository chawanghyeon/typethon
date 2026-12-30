use std::fmt::Write;

use mir::types::syntax::Name;
use mir::types::syntax::diagnostics::{Span, large};
use mir::types::{LocalId, Type};
use mir::{Block, Body, End, Operand, StepKind};

use crate::emit::Out;
use crate::kinds::{answer, held};

pub(crate) struct FuncOut<'o, 'a> {
    pub(crate) out: &'o mut Out<'a>,
    pub(crate) body: &'o Body,
    pub(crate) code: String,
    made: usize,
}

impl<'o, 'a> FuncOut<'o, 'a> {
    pub(crate) fn new(out: &'o mut Out<'a>, body: &'o Body) -> Self {
        Self { out, body, code: String::new(), made: 0 }
    }

    pub(crate) fn whole(mut self, is_recursive: bool) -> String {
        let id = self.body.id.0;
        let mut params = Vec::new();
        for (at, local) in self.body.locals.iter().take(self.body.params).enumerate() {
            params.push(format!("{} %p{at}", held(&local.kind)));
        }
        let result = answer(&self.body.result);
        let _ = writeln!(self.code, "define internal {result} @f{id}({}) {{", params.join(", "));
        for (at, local) in self.body.locals.iter().enumerate() {
            if local.kind != Type::None {
                let _ = writeln!(self.code, "  %l{at} = alloca {}", held(&local.kind));
            }
            if at < self.body.params {
                let _ = writeln!(self.code, "  store {} %p{at}, ptr %l{at}", held(&local.kind));
            }
        }
        if is_recursive {
            self.stack_check();
        }
        self.code.push_str("  br label %b0\n");
        let body = self.body;
        for (at, block) in body.blocks.iter().enumerate() {
            self.block(at, block);
        }
        self.code.push_str("}\n");
        self.code
    }

    fn stack_check(&mut self) {
        self.out.declare("llvm.frameaddress.p0", "ptr @llvm.frameaddress.p0(i32)");
        let frame = self.line("call ptr @llvm.frameaddress.p0(i32 0)");
        let limit = self.line("load ptr, ptr @tt_state");
        let full = self.line(&format!("icmp ult ptr {frame}, {limit}"));
        let _ = writeln!(self.code, "  br i1 {full}, label %full, label %fits\nfull:");
        let span = self.out.signature(self.body.id).span;
        self.raise("RecursionError", "maximum recursion depth exceeded", span);
        self.code.push_str("fits:\n");
    }

    pub(crate) fn line(&mut self, text: &str) -> String {
        let name = format!("%v{}", self.made);
        self.made += 1;
        let _ = writeln!(self.code, "  {name} = {text}");
        name
    }

    pub(crate) fn kind(&self, local: LocalId) -> &'o Type {
        &self.body.locals[large(local.0)].kind
    }

    pub(crate) fn store(&mut self, local: LocalId, value: &str) {
        let _ = writeln!(self.code, "  store {} {value}, ptr %l{}", held(self.kind(local)), local.0);
    }

    pub(crate) fn operand(&mut self, operand: &Operand) -> String {
        match operand {
            Operand::Constant(value) => self.out.texts.literal(value),
            Operand::Local(local) => {
                let of = held(self.kind(*local));
                self.line(&format!("load {of}, ptr %l{}", local.0))
            }
        }
    }

    fn block(&mut self, at: usize, block: &Block) {
        let _ = writeln!(self.code, "b{at}:");
        for step in &block.steps {
            match &step.kind {
                StepKind::Read(_) => {}
                StepKind::Set(into, value) => {
                    let made = self.value(value, self.kind(*into));
                    self.store(*into, &made);
                }
                StepKind::SetGlobal(at, value) => {
                    let of = held(&self.out.unit.program.values[*at].kind);
                    let made = self.operand(value);
                    let _ = writeln!(self.code, "  store {of} {made}, ptr @value{at}");
                }
                StepKind::Checked { op, left, right, into, failed } => {
                    self.checked(*op, (left, right), (*into, *failed));
                }
            }
        }
        self.end(block);
    }

    fn end(&mut self, block: &Block) {
        match &block.end {
            End::Goto(next) => {
                let _ = writeln!(self.code, "  br label %b{}", next.0);
            }
            End::Branch(test, then, other) => {
                let test = self.operand(test);
                let _ = writeln!(self.code, "  br i1 {test}, label %b{}, label %b{}", then.0, other.0);
            }
            End::Return(value) => self.returned(value.as_ref()),
            End::Raise { name, message } => self.raise(name, message, block.span),
            End::Call { func, args, into, next } => {
                self.call(*func, args, *into, block.span);
                let _ = writeln!(self.code, "  br label %b{}", next.0);
            }
            End::Never => self.code.push_str("  unreachable\n"),
        }
    }

    fn returned(&mut self, value: Option<&Operand>) {
        let result = &self.body.result;
        let Some(value) = value.filter(|_| *result != Type::None) else {
            self.code.push_str("  ret i1 false\n");
            return;
        };
        let made = self.operand(value);
        let whole = answer(result);
        let filled = self.line(&format!(
            "insertvalue {whole} {{ i1 false, {} undef }}, {} {made}, 1",
            held(result),
            held(result)
        ));
        let _ = writeln!(self.code, "  ret {whole} {filled}");
    }

    fn raise(&mut self, name: &str, message: &str, span: Span) {
        self.out.declare("tt_raise", "void @tt_raise(ptr, ptr, i64, ptr, i64) cold");
        let (kind, text) = (self.out.texts.name(name), self.out.texts.name(message));
        let (long, wide) = (name.len(), message.len());
        let _ = writeln!(
            self.code,
            "  call void @tt_raise(ptr @tt_state, ptr {kind}, i64 {long}, ptr {text}, i64 {wide})"
        );
        self.unwind(span);
    }

    pub(crate) fn unwind(&mut self, span: Span) {
        if span.file == 0 {
            self.out.declare("tt_passed", "void @tt_passed(ptr, ptr) cold");
            let place = self.place(span);
            let _ = writeln!(self.code, "  call void @tt_passed(ptr @tt_state, ptr {place})");
        }
        let result = &self.body.result;
        if *result == Type::None {
            self.code.push_str("  ret i1 true\n");
        } else {
            let _ = writeln!(self.code, "  ret {} {{ i1 true, {} undef }}", answer(result), held(result));
        }
    }

    fn place(&mut self, span: Span) -> String {
        let sources = self.out.unit.sources;
        let path = sources.0.get(large(span.file)).map_or("", |s| s.path.as_str());
        let name: Name = self.out.signature(self.body.id).name.clone();
        let (file, func) = (self.out.texts.name(path), self.out.texts.name(&name));
        let at = self.out.places;
        self.out.places += 1;
        let _ = writeln!(
            self.out.constants,
            "@place{at} = private unnamed_addr constant {{ ptr, i64, ptr, i64, i64 }} {{ ptr {file}, i64 {}, ptr {func}, i64 {}, i64 {} }}",
            path.len(),
            name.len(),
            sources.line(span)
        );
        format!("@place{at}")
    }
}
