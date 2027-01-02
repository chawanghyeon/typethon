use types::syntax::Compare;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::{ClassId, ExprId, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::expr::objects::order;

impl FnCx<'_, '_> {
    pub(crate) fn incomparable(
        &mut self,
        op: Compare,
        (left, right): (ExprId, ExprId),
        span: Span,
    ) -> Checked<ExprId> {
        let (a, b) = (&self.of(left), &self.of(right));
        if a != b {
            let text = format!("unsupported operand types {a} and {b}");
            let fix = self.sides_met(left, right).or_else(|| self.typed_side(left, right));
            return self.fail_near(Code::UnsupportedOperator, span, text, fix);
        }
        if self.is_error(a)? {
            let text = "exceptions compare by identity in CPython, and Exception values here are copies";
            let help = Fix::help("compare `type(e).__name__` or `str(e)`");
            return self.fail_with(Code::UnsupportedOperator, span, text.to_owned(), help);
        }
        let is_equality = matches!(op, Compare::Eq | Compare::NotEq);
        let (text, help) = match a.class() {
            Some(id) if self.world.members_of(id).is_some() => (
                format!("the members of `{a}` have no order, as in CPython"),
                "compare their `.value`s".to_owned(),
            ),
            Some(id) if is_equality && self.is_written(id) => self.by_identity(a, id),
            Some(id) if self.orders_some(id) => (
                format!("`{a}` has no method for `{}`; CPython raises TypeError here", symbol(op)),
                "define the method, or compare with an operator the class defines".to_owned(),
            ),
            _ => {
                let text = format!("unsupported comparison for {a}");
                return self.fail(Code::UnsupportedOperator, span, text);
            }
        };
        self.fail_with(Code::UnsupportedOperator, span, text, Fix::help(help))
    }
}

fn symbol(op: Compare) -> &'static str {
    match op {
        Compare::Eq => "==",
        Compare::NotEq => "!=",
        Compare::Less => "<",
        Compare::LessEq => "<=",
        Compare::More => ">",
        _ => ">=",
    }
}

impl FnCx<'_, '_> {
    fn is_written(&self, id: ClassId) -> bool {
        self.world.class_decls[self.world.infos[large(id.0)].decl].in_program()
    }

    fn orders_some(&self, id: ClassId) -> bool {
        let all = [Compare::Less, Compare::LessEq, Compare::More, Compare::MoreEq];
        self.is_written(id) && all.iter().any(|op| self.world.find_method(id, order(*op).0).is_some())
    }

    fn by_identity(&self, a: &Type, id: ClassId) -> (String, String) {
        let above = self.world.classes[id].base.map(|base| Type::Class(base, "".into()));
        let above = above.and_then(|above| self.world.data_home(&above));
        let above =
            above.filter(|above| self.world.infos[large(above.0)].data.is_some_and(|data| data.equals));
        let text = match above {
            Some(above) => format!(
                "CPython compares `{a}` objects by the fields of `{}` alone, whose `==` they inherit",
                self.world.classes[above].name
            ),
            None => format!("`{a}` objects compare by identity in CPython"),
        };
        let is_data = self.world.infos[large(id.0)].data.is_some();
        let written = if is_data { "remove `eq=False`" } else { "add `@dataclass`" };
        (text, format!("{written} to compare fields"))
    }
}
