use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write;

use mir::Body;
use mir::types::syntax::Literal;
use mir::types::syntax::diagnostics::{Sources, large};
use mir::types::{FuncId, Program, Signature, Type};

use crate::borders;
use crate::callers::{Callers, GLOBAL};
use crate::func::FuncOut;
use crate::glue::Glue;
use crate::kinds::{Kinds, Texts};
use crate::marks::Marks;
use crate::recursion::recursive;
use crate::shared::TEXTS;

pub enum Entry<'a> {
    Main,
    Named(&'a str),
    Module(&'a str),
}

pub struct Unit<'a> {
    pub program: &'a Program,
    pub bodies: &'a [Body],
    pub sources: &'a Sources,
}

pub(crate) struct Out<'a> {
    pub(crate) unit: &'a Unit<'a>,
    pub(crate) kinds: Kinds<'a>,
    pub(crate) texts: Texts,
    pub(crate) constants: String,
    pub(crate) declared: BTreeMap<String, String>,
    pub(crate) values: Vec<String>,
    pub(crate) deep_frames: bool,
    pub(crate) glued: BTreeMap<(Glue, Type), String>,
    pub(crate) marks: Marks,
    pub(crate) waiting: Vec<(Glue, Type)>,
    pub(crate) callers: Callers,
    written: BTreeSet<FuncId>,
}

const STATE: &str = "@tt_state = internal global [2048 x i64] zeroinitializer, align 16\n";

const DECLARED: &str = "declare double @llvm.floor.f64(double)
declare double @llvm.rint.f64(double)
declare double @llvm.trunc.f64(double)
declare double @llvm.fabs.f64(double)
declare double @llvm.pow.f64(double, double)
declare double @llvm.copysign.f64(double, double)
";

pub fn emit(unit: &Unit, entry: &Entry) -> String {
    let mut marks = Marks::default();
    let mut out = Out {
        unit,
        kinds: Kinds::new(&unit.program.classes),
        texts: Texts::new(),
        constants: String::new(),
        declared: BTreeMap::new(),
        values: unit.program.values.iter().map(|value| marks.mark(&value.name)).collect(),
        deep_frames: false,
        callers: Callers::of(unit),
        written: unit.bodies.iter().map(|body| body.id).collect(),
        glued: BTreeMap::new(),
        marks: Marks::default(),
        waiting: Vec::new(),
    };
    let recursive = recursive(unit);
    out.deep_frames = unit.bodies.iter().any(|body| body.gives.is_some() && recursive.contains(&body.id));
    let mut code = String::new();
    for body in unit.bodies {
        code.push_str(&FuncOut::new(&mut out, body).whole(recursive.contains(&body.id)));
    }
    code.push_str(&match entry {
        Entry::Main => borders::main(&mut out, "main"),
        Entry::Named(name) => borders::main(&mut out, name),
        Entry::Module(name) => borders::module(&mut out, name),
    });
    out.globals();
    code.push_str(&out.infos());
    code.push_str(&out.glues());
    let mut whole = format!("{STATE}{GLOBAL}{TEXTS}{DECLARED}{}{}", out.frames(), out.kinds.declared());
    whole.push_str(&out.texts.out);
    whole.push_str(&out.constants);
    whole.push_str(&code);
    for line in out.declared.values() {
        whole.push_str(line);
    }
    whole.push_str("!0 = !{!\"branch_weights\", i32 1, i32 100000}\n");
    whole.push_str("!1 = !{!\"branch_weights\", i32 100000, i32 1}\n");
    whole
}

pub fn chooser(names: &[String]) -> String {
    let mut out = String::from("declare i64 @tt_chosen(i32, ptr)\ndefine i32 @main(i32 %n, ptr %args) {\n");
    out.push_str("  %at = call i64 @tt_chosen(i32 %n, ptr %args)\n  %left = sub i32 %n, 1\n  %rest = getelementptr ptr, ptr %args, i64 1\n  switch i64 %at, label %none [");
    for at in 0..names.len() {
        let _ = write!(out, " i64 {at}, label %b{at}");
    }
    out.push_str(" ]\nnone:\n  ret i32 2\n");
    for (at, name) in names.iter().enumerate() {
        let _ = writeln!(out, "b{at}:\n  %r{at} = call i32 @{name}(i32 %left, ptr %rest)\n  ret i32 %r{at}");
    }
    out.push_str("}\n");
    for name in names {
        let _ = writeln!(out, "declare i32 @{name}(i32, ptr)");
    }
    out
}

impl<'a> Out<'a> {
    pub(crate) fn signature(&self, id: FuncId) -> &'a Signature {
        &self.unit.program.signatures[large(id.0)]
    }

    pub(crate) fn has_body(&self, id: FuncId) -> bool {
        self.written.contains(&id)
    }

    pub(crate) fn symbol(&self, id: FuncId) -> String {
        format!("@\"{}\"", self.signature(id).symbol)
    }

    fn globals(&mut self) {
        for (value, mark) in self.unit.program.values.iter().zip(&self.values) {
            let is_plain = |start: &&Literal| crate::kinds::literal_kind(start) == value.kind;
            let start = value.start.as_ref().filter(is_plain);
            let start = start.map_or("zeroinitializer".to_owned(), |start| self.texts.literal(start));
            let held = self.kinds.held(&value.kind);
            let _ = writeln!(self.constants, "@value.{mark} = internal global {held} {start}");
            if value.start.is_none() {
                let _ = writeln!(self.constants, "@made.{mark} = internal global i1 false");
            }
        }
    }

    pub(crate) fn declare(&mut self, name: &str, line: &str) {
        self.declared.insert(name.to_owned(), format!("declare {line}\n"));
    }
}
