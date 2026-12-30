use ruff_python_ast as py;

use crate::Reader;
use crate::tree::{Binary, Call, Compare, ExprId, ExprKind, Keyword, Literal, Name, Unary};

impl Reader {
    pub(crate) fn expr(&mut self, expr: &py::Expr) -> ExprId {
        let kind = match expr {
            py::Expr::Name(e) => ExprKind::Name(Name::from(e.id.as_str())),
            py::Expr::BinOp(e) => ExprKind::Binary(binary(e.op), self.expr(&e.left), self.expr(&e.right)),
            py::Expr::UnaryOp(e) => self.unary(e),
            py::Expr::BoolOp(e) => self.bool_op(e),
            py::Expr::Compare(e) => self.compare(e),
            py::Expr::If(e) => ExprKind::Choice {
                test: self.expr(&e.test),
                then: self.expr(&e.body),
                other: self.expr(&e.orelse),
            },
            py::Expr::Call(e) => ExprKind::Call(self.call(e)),
            py::Expr::Attribute(e) => ExprKind::Attribute(self.expr(&e.value), Name::from(e.attr.as_str())),
            py::Expr::Subscript(e) => ExprKind::Subscript(self.expr(&e.value), self.expr(&e.slice)),
            py::Expr::EllipsisLiteral(_) => ExprKind::Ellipsis,
            other => literal(other).map_or(ExprKind::Other("this expression"), ExprKind::Literal),
        };
        let span = self.span(expr);
        self.exprs.add(kind, span)
    }

    fn exprs(&mut self, exprs: &[py::Expr]) -> Vec<ExprId> {
        exprs.iter().map(|e| self.expr(e)).collect()
    }

    fn unary(&mut self, e: &py::ExprUnaryOp) -> ExprKind {
        let op = match e.op {
            py::UnaryOp::USub => Unary::Neg,
            py::UnaryOp::UAdd => Unary::Pos,
            py::UnaryOp::Invert => Unary::Invert,
            py::UnaryOp::Not => Unary::Not,
        };
        match (op, literal(&e.operand)) {
            (Unary::Neg, Some(Literal::HugeInt)) if is_least(&e.operand) => {
                ExprKind::Literal(Literal::Int(i64::MIN))
            }
            (Unary::Neg, Some(Literal::Int(n))) => ExprKind::Literal(Literal::Int(-n)),
            (Unary::Neg, Some(Literal::Float(x))) => ExprKind::Literal(Literal::Float(-x)),
            _ => ExprKind::Unary(op, self.expr(&e.operand)),
        }
    }

    fn bool_op(&mut self, e: &py::ExprBoolOp) -> ExprKind {
        let values = self.exprs(&e.values);
        match e.op {
            py::BoolOp::And => ExprKind::And(values),
            py::BoolOp::Or => ExprKind::Or(values),
        }
    }

    fn compare(&mut self, e: &py::ExprCompare) -> ExprKind {
        let operands: Vec<ExprId> = e.operands.iter().map(|o| self.expr(o)).collect();
        let Some((first, rest)) = operands.split_first() else {
            return ExprKind::Other("an empty comparison");
        };
        ExprKind::Compare(*first, e.ops.iter().map(|op| compare(*op)).zip(rest.iter().copied()).collect())
    }

    fn call(&mut self, e: &py::ExprCall) -> Call {
        let callee = self.expr(&e.func);
        let args = self.exprs(&e.arguments.args);
        let keywords = e.arguments.keywords.iter().map(|k| Keyword {
            name: k.arg.as_ref().map(|name| Name::from(name.as_str())),
            value: self.expr(&k.value),
            span: self.span(k),
        });
        Call { callee, args, keywords: keywords.collect() }
    }
}

fn literal(expr: &py::Expr) -> Option<Literal> {
    match expr {
        py::Expr::NoneLiteral(_) => Some(Literal::None),
        py::Expr::BooleanLiteral(e) => Some(Literal::Bool(e.value)),
        py::Expr::StringLiteral(e) => Some(Literal::Str(Name::from(e.value.to_str()))),
        py::Expr::NumberLiteral(e) => match &e.value {
            py::Number::Int(n) => Some(n.as_i64().map_or(Literal::HugeInt, Literal::Int)),
            py::Number::Float(x) => Some(Literal::Float(*x)),
            py::Number::Complex { .. } => None,
        },
        _ => None,
    }
}

fn is_least(expr: &py::Expr) -> bool {
    let py::Expr::NumberLiteral(e) = expr else {
        return false;
    };
    matches!(&e.value, py::Number::Int(n) if n.as_u64() == Some(i64::MIN.unsigned_abs()))
}

pub(crate) fn binary(op: py::Operator) -> Binary {
    match op {
        py::Operator::Add => Binary::Add,
        py::Operator::Sub => Binary::Sub,
        py::Operator::Mult => Binary::Mul,
        py::Operator::MatMult => Binary::MatMul,
        py::Operator::Div => Binary::Div,
        py::Operator::Mod => Binary::Mod,
        py::Operator::Pow => Binary::Pow,
        py::Operator::LShift => Binary::LeftShift,
        py::Operator::RShift => Binary::RightShift,
        py::Operator::BitOr => Binary::BitOr,
        py::Operator::BitXor => Binary::BitXor,
        py::Operator::BitAnd => Binary::BitAnd,
        py::Operator::FloorDiv => Binary::FloorDiv,
    }
}

fn compare(op: py::CmpOp) -> Compare {
    match op {
        py::CmpOp::Eq => Compare::Eq,
        py::CmpOp::NotEq => Compare::NotEq,
        py::CmpOp::Lt => Compare::Less,
        py::CmpOp::LtE => Compare::LessEq,
        py::CmpOp::Gt => Compare::More,
        py::CmpOp::GtE => Compare::MoreEq,
        py::CmpOp::Is => Compare::Is,
        py::CmpOp::IsNot => Compare::IsNot,
        py::CmpOp::In => Compare::In,
        py::CmpOp::NotIn => Compare::NotIn,
    }
}
