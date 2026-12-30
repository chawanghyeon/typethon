use std::fmt::Write;

use mir::types::syntax::diagnostics::Span;
use mir::types::syntax::{Binary, Compare, Unary};
use mir::types::{FuncId, LocalId, Type};
use mir::{Operand, Value};

use crate::emit::Native;
use crate::func::FuncOut;
use crate::kinds::{answer, held};

fn int_op(op: Binary) -> &'static str {
    match op {
        Binary::Add => "add",
        Binary::Sub => "sub",
        Binary::Mul => "mul",
        Binary::BitAnd => "and",
        Binary::BitOr => "or",
        Binary::LeftShift => "shl",
        Binary::RightShift => "ashr",
        _ => "xor",
    }
}

fn float_op(op: Binary) -> &'static str {
    match op {
        Binary::Add => "fadd",
        Binary::Sub => "fsub",
        Binary::Mul => "fmul",
        Binary::Mod => "frem",
        _ => "fdiv",
    }
}

fn compare(op: Compare, is_float: bool) -> &'static str {
    let (int, float) = match op {
        Compare::Less => ("slt", "olt"),
        Compare::LessEq => ("sle", "ole"),
        Compare::More => ("sgt", "ogt"),
        Compare::MoreEq => ("sge", "oge"),
        Compare::NotEq => ("ne", "une"),
        _ => ("eq", "oeq"),
    };
    if is_float { float } else { int }
}

impl FuncOut<'_, '_> {
    fn of(&self, operand: &Operand) -> Type {
        use mir::types::syntax::Literal;
        match operand {
            Operand::Local(local) => self.kind(*local).clone(),
            Operand::Constant(Literal::Float(_)) => Type::Float,
            Operand::Constant(Literal::Bool(_)) => Type::Bool,
            Operand::Constant(Literal::Str(_)) => Type::Str,
            Operand::Constant(Literal::None) => Type::None,
            Operand::Constant(Literal::Int(_) | Literal::HugeInt) => Type::Int,
        }
    }

    pub(crate) fn value(&mut self, value: &Value, into: &Type) -> String {
        match value {
            Value::Use(of) => self.operand(of),
            Value::Global(at) => self.line(&format!("load {}, ptr @value{at}", held(into))),
            Value::Unary(op, of) => {
                let made = self.operand(of);
                match op {
                    Unary::Neg => self.line(&format!("fneg double {made}")),
                    Unary::Not => self.line(&format!("xor i1 {made}, true")),
                    Unary::Invert | Unary::Pos => self.line(&format!("xor i64 {made}, -1")),
                }
            }
            Value::Binary(op, left, right) => {
                let (a, b) = (self.operand(left), self.operand(right));
                self.binary(*op, (&a, &b), into)
            }
            Value::Compare(op, left, right) => {
                let of = self.of(left);
                let (a, b) = (self.operand(left), self.operand(right));
                let is_float = of == Type::Float;
                let how = if is_float { "fcmp" } else { "icmp" };
                self.line(&format!("{how} {} {} {a}, {b}", compare(*op, is_float), held(&of)))
            }
            Value::Convert(of) => {
                let made = self.operand(of);
                if *into == Type::Float {
                    self.line(&format!("sitofp i64 {made} to double"))
                } else {
                    self.line(&format!("zext i1 {made} to i64"))
                }
            }
        }
    }

    fn binary(&mut self, op: Binary, (a, b): (&str, &str), into: &Type) -> String {
        if *into == Type::Float {
            return self.line(&format!("{} double {a}, {b}", float_op(op)));
        }
        if !matches!(op, Binary::FloorDiv | Binary::Mod) {
            return self.line(&format!("{} {} {a}, {b}", int_op(op), held(into)));
        }
        let minus = self.line(&format!("icmp eq i64 {b}, -1"));
        let by = if op == Binary::Mod {
            self.line(&format!("select i1 {minus}, i64 1, i64 {b}"))
        } else {
            b.to_owned()
        };
        let rest = self.line(&format!("srem i64 {a}, {by}"));
        let uneven = self.line(&format!("icmp ne i64 {rest}, 0"));
        let signs = self.line(&format!("xor i64 {rest}, {by}"));
        let apart = self.line(&format!("icmp slt i64 {signs}, 0"));
        let moved = self.line(&format!("and i1 {uneven}, {apart}"));
        if op == Binary::Mod {
            let shifted = self.line(&format!("add i64 {rest}, {by}"));
            return self.line(&format!("select i1 {moved}, i64 {shifted}, i64 {rest}"));
        }
        let whole = self.line(&format!("sdiv i64 {a}, {by}"));
        let one = self.line(&format!("sext i1 {moved} to i64"));
        self.line(&format!("add i64 {whole}, {one}"))
    }

    pub(crate) fn checked(
        &mut self,
        op: Binary,
        (left, right): (&Operand, &Operand),
        into: (LocalId, LocalId),
    ) {
        let name = match op {
            Binary::Add => "llvm.sadd.with.overflow.i64",
            Binary::Sub => "llvm.ssub.with.overflow.i64",
            _ => "llvm.smul.with.overflow.i64",
        };
        self.out.declare(name, &format!("{{ i64, i1 }} @{name}(i64, i64)"));
        let (a, b) = (self.operand(left), self.operand(right));
        let both = self.line(&format!("call {{ i64, i1 }} @{name}(i64 {a}, i64 {b})"));
        let result = self.line(&format!("extractvalue {{ i64, i1 }} {both}, 0"));
        let failed = self.line(&format!("extractvalue {{ i64, i1 }} {both}, 1"));
        self.store(into.0, &result);
        self.store(into.1, &failed);
    }

    pub(crate) fn call(&mut self, func: FuncId, args: &[Operand], into: Option<LocalId>, span: Span) {
        if !self.out.has_body(func) {
            return self.native(func, args, into, span);
        }
        let mut given = Vec::new();
        for arg in args {
            let of = held(&self.of(arg));
            let made = self.operand(arg);
            given.push(format!("{of} {made}"));
        }
        let result = &self.out.signature(func).result;
        let whole = answer(result);
        let made = self.line(&format!("call {whole} @f{}({})", func.0, given.join(", ")));
        let Some(into) = into else {
            return self.guard(&made, span);
        };
        let raised = self.line(&format!("extractvalue {whole} {made}, 0"));
        self.guard(&raised, span);
        let value = self.line(&format!("extractvalue {whole} {made}, 1"));
        self.store(into, &value);
    }

    fn guard(&mut self, raised: &str, span: Span) {
        let at = raised.trim_start_matches('%');
        let _ = writeln!(self.code, "  br i1 {raised}, label %x{at}, label %n{at}\nx{at}:");
        self.unwind(span);
        let _ = writeln!(self.code, "n{at}:");
    }

    fn native(&mut self, func: FuncId, args: &[Operand], into: Option<LocalId>, span: Span) {
        let made = match self.out.native(func) {
            Native::Inline(line) => {
                let mut whole = line.to_owned();
                for (at, arg) in args.iter().enumerate() {
                    let made = self.operand(arg);
                    whole = whole.replace(&format!("{{{at}}}"), &made);
                }
                self.line(&whole)
            }
            Native::Called { name, raises } => {
                let given = self.passed(args);
                let of = into.map_or("zeroext i1", |into| held(self.kind(into)));
                let made = self.line(&format!("call {of} @{name}({given})"));
                if raises {
                    return self.guard(&made, span);
                }
                made
            }
        };
        if let Some(into) = into {
            self.store(into, &made);
        }
    }

    fn passed(&mut self, args: &[Operand]) -> String {
        let mut given = vec!["ptr @tt_state".to_owned()];
        for arg in args {
            let of = self.of(arg);
            let made = self.operand(arg);
            if of == Type::Str {
                let start = self.line(&format!("extractvalue {{ ptr, i64 }} {made}, 0"));
                let long = self.line(&format!("extractvalue {{ ptr, i64 }} {made}, 1"));
                given.extend([format!("ptr {start}"), format!("i64 {long}")]);
            } else {
                let wide = if of == Type::Bool { " zeroext" } else { "" };
                given.push(format!("{}{wide} {made}", held(&of)));
            }
        }
        given.join(", ")
    }
}
