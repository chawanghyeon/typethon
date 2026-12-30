use std::collections::{BTreeMap, HashSet};
use std::fmt::Write;

use mir::Body;
use mir::types::syntax::diagnostics::{Sources, large};
use mir::types::{FuncId, Program, Signature, Type};

use crate::borders;
use crate::func::FuncOut;
use crate::kinds::{Texts, held};
use crate::recursion::recursive;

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
    pub(crate) texts: Texts,
    pub(crate) constants: String,
    pub(crate) declared: BTreeMap<String, String>,
    pub(crate) places: usize,
    written: HashSet<FuncId>,
}

const STATE: &str = "@tt_state = internal global [2048 x i64] zeroinitializer, align 16\n";

const NATIVE: [(&str, &str); 10] = [
    ("raw_floor", "call double @llvm.floor.f64(double {0})"),
    ("raw_rint", "call double @llvm.rint.f64(double {0})"),
    ("raw_trunc", "call double @llvm.trunc.f64(double {0})"),
    ("raw_abs", "call double @llvm.fabs.f64(double {0})"),
    ("raw_pow", "call double @llvm.pow.f64(double {0}, double {1})"),
    ("raw_copysign", "call double @llvm.copysign.f64(double {0}, double {1})"),
    ("raw_remainder", "frem double {0}, {1}"),
    ("raw_whole", "fptosi double {0} to i64"),
    ("raw_shift_left", "shl i64 {0}, {1}"),
    ("raw_shift_right", "ashr i64 {0}, {1}"),
];

const DECLARED: &str = "declare double @llvm.floor.f64(double)
declare double @llvm.rint.f64(double)
declare double @llvm.trunc.f64(double)
declare double @llvm.fabs.f64(double)
declare double @llvm.pow.f64(double, double)
declare double @llvm.copysign.f64(double, double)
";

pub(crate) enum Native {
    Inline(&'static str),
    Called { name: String, raises: bool },
}

pub fn emit(unit: &Unit, entry: &Entry) -> String {
    let mut out = Out {
        unit,
        texts: Texts::new(),
        constants: String::new(),
        declared: BTreeMap::new(),
        places: 0,
        written: unit.bodies.iter().map(|body| body.id).collect(),
    };
    let recursive = recursive(unit.bodies);
    let mut code = String::new();
    for body in unit.bodies {
        code.push_str(&FuncOut::new(&mut out, body).whole(recursive.contains(&body.id)));
    }
    for (at, value) in unit.program.values.iter().enumerate() {
        let start = out.texts.literal(&value.start);
        let _ = writeln!(out.constants, "@value{at} = internal global {} {start}", held(&value.kind));
    }
    code.push_str(&match entry {
        Entry::Main => borders::main(&mut out, "main"),
        Entry::Named(name) => borders::main(&mut out, name),
        Entry::Module(name) => borders::module(&mut out, name),
    });
    let mut whole = format!("{STATE}{DECLARED}");
    whole.push_str(&out.texts.out);
    whole.push_str(&out.constants);
    whole.push_str(&code);
    for line in out.declared.values() {
        whole.push_str(line);
    }
    whole
}

pub fn chooser(names: &[String]) -> String {
    let mut out = String::from("declare i64 @tt_chosen(i32, ptr)\ndefine i32 @main(i32 %n, ptr %args) {\n");
    out.push_str("  %at = call i64 @tt_chosen(i32 %n, ptr %args)\n  switch i64 %at, label %none [");
    for at in 0..names.len() {
        let _ = write!(out, " i64 {at}, label %b{at}");
    }
    out.push_str(" ]\nnone:\n  ret i32 2\n");
    for (at, name) in names.iter().enumerate() {
        let _ = writeln!(out, "b{at}:\n  %r{at} = call i32 @{name}(i32 %n, ptr %args)\n  ret i32 %r{at}");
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

    pub(crate) fn native(&mut self, id: FuncId) -> Native {
        let signature = self.signature(id);
        if let Some((_, line)) = NATIVE.iter().find(|(name, _)| *name == &*signature.name) {
            return Native::Inline(line);
        }
        let name = format!("tt_{}", signature.name);
        let mut wanted = vec!["ptr"];
        for param in &signature.params {
            wanted.extend(match param.kind {
                Type::Str => vec!["ptr", "i64"],
                Type::Bool => vec!["i1 zeroext"],
                _ => vec![held(&param.kind)],
            });
        }
        let raises = signature.result == Type::None;
        let result = if raises { "zeroext i1" } else { held(&signature.result) };
        self.declared.insert(name.clone(), format!("declare {result} @{name}({})\n", wanted.join(", ")));
        Native::Called { name, raises }
    }

    pub(crate) fn declare(&mut self, name: &str, line: &str) {
        self.declared.insert(name.to_owned(), format!("declare {line}\n"));
    }
}
