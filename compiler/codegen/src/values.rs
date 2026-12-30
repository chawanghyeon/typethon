use mir::types::syntax::{Binary, Compare, Unary};
use mir::types::{LocalId, Type};
use mir::{Operand, Value};

use crate::func::FuncOut;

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
    pub(crate) fn of(&self, operand: &Operand) -> Type {
        match operand {
            Operand::Constant(value) => crate::kinds::literal_kind(value),
            Operand::Copy(place) | Operand::Move(place) | Operand::Peek(place) | Operand::Refer(place, _) => {
                self.kind(place)
            }
        }
    }

    pub(crate) fn computed(&mut self, value: &Value, into: &Type) -> String {
        match value {
            Value::Unary(op, of) => {
                let made = self.bits(of);
                match op {
                    Unary::Neg => self.line(&format!("fneg double {made}")),
                    Unary::Not => self.line(&format!("xor i1 {made}, true")),
                    Unary::Invert | Unary::Pos => self.line(&format!("xor i64 {made}, -1")),
                }
            }
            Value::Binary(op, left, right) => {
                let (a, b) = (self.bits(left), self.bits(right));
                self.binary(*op, (&a, &b), into)
            }
            Value::Compare(op, left, right) => {
                let of = self.of(left);
                let (a, b) = (self.bits(left), self.bits(right));
                let is_float = of == Type::Float;
                let how = if is_float { "fcmp" } else { "icmp" };
                let held = self.out.kinds.held(&of);
                self.line(&format!("{how} {} {held} {a}, {b}", compare(*op, is_float)))
            }
            Value::Convert(of) => {
                let made = self.bits(of);
                let (from, to) =
                    if *into == Type::Float { ("sitofp i64", "double") } else { ("zext i1", "i64") };
                self.line(&format!("{from} {made} to {to}"))
            }
            _ => self.tested(value),
        }
    }

    fn tested(&mut self, value: &Value) -> String {
        match value {
            Value::Is(place, members) => self.is_one_of(place, members),
            Value::IsClass(place, class) => {
                let at = self.address(place);
                let info = self.line(&format!("load ptr, ptr {at}"));
                self.is_class(&info, *class)
            }
            Value::Raised(classes) => self.raised_class(classes),
            _ => "false".to_owned(),
        }
    }

    fn binary(&mut self, op: Binary, (a, b): (&str, &str), into: &Type) -> String {
        if *into == Type::Float {
            return self.line(&format!("{} double {a}, {b}", float_op(op)));
        }
        if !matches!(op, Binary::FloorDiv | Binary::Mod) {
            let held = self.out.kinds.held(into);
            return self.line(&format!("{} {held} {a}, {b}", int_op(op)));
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
        let (a, b) = (self.bits(left), self.bits(right));
        let both = self.line(&format!("call {{ i64, i1 }} @{name}(i64 {a}, i64 {b})"));
        let result = self.line(&format!("extractvalue {{ i64, i1 }} {both}, 0"));
        let failed = self.line(&format!("extractvalue {{ i64, i1 }} {both}, 1"));
        self.store(into.0, &result);
        self.store(into.1, &failed);
    }

    fn store(&mut self, local: LocalId, value: &str) {
        let held = self.out.kinds.held(self.local_kind(local));
        self.add(&format!("store {held} {value}, ptr %l{}", local.0));
    }
}
