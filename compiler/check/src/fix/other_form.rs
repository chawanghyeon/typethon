use types::syntax::StmtKind;
use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::{ExprId, ExprKind, Type};

use crate::Failed;
use crate::context::FnCx;
use declare::func::funcs::told_by;

const ITEM: &str = "__getitem__";

impl FnCx<'_, '_> {
    pub(crate) fn raising_form(&self, made: ExprId) -> Option<Fix> {
        let (edit, is_item) = self.other_form(made)?;
        let told = format!("write `{}`, which stops the program where this is None", edit.text);
        (!is_item).then(|| Fix::unsafe_one(told, vec![edit]))
    }

    pub(crate) fn asking_form(&self, made: ExprId) -> Option<Fix> {
        let (edit, is_item) = self.other_form(made)?;
        let told = format!("write `{}`, which gives None where this stops the program", edit.text);
        is_item.then(|| Fix::safe(told, vec![edit]))
    }

    pub(crate) fn unfit(&mut self, made: ExprId, wanted: &Type, span: Span) -> Option<Failed> {
        let told = self.told_of(made);
        self.not_a_part(&told, wanted, span).or_else(|| self.lacks_item(made, wanted, span))
    }

    fn lacks_item(&mut self, made: ExprId, wanted: &Type, span: Span) -> Option<Failed> {
        let fix = self.raising_form(made)?;
        let some = self.of(made).without(|one| *one == Type::None);
        if !self.world.fits(&some, wanted) {
            return None;
        }
        let text = format!("this must be {wanted}, and it may be None");
        self.fail_with::<()>(Code::OptionalValue, span, text, fix).err()
    }

    fn other_form(&self, made: ExprId) -> Option<(Edit, bool)> {
        let (func, args) = match &self.tree[made].kind {
            ExprKind::Member(of) | ExprKind::Copy(of) => return self.other_form(*of),
            ExprKind::Call(func, args) => (self.world.func(*func), args),
            _ => return None,
        };
        let [of, key] = args[..] else { return None };
        if func.home.is_none() || func.scope.in_program() {
            return None;
        }
        let held = match self.of(of) {
            Type::Lent(held) | Type::To(held) => (*held).clone(),
            held => held,
        };
        let (home, at) = self.world.find_method(held.class()?, ITEM)?;
        let class = &self.world.class_decls[home];
        let StmtKind::Function(item) = &class.decl.body[at].kind else { return None };
        let asks = told_by(&self.world.units[class.unit].module.exprs, &item.decorators, "raises_for")?;
        let is_item = &*func.name == ITEM;
        if !is_item && func.name.split("__").next() != Some(&*asks) {
            return None;
        }
        let text = |id: ExprId| self.world.input.sources.text(self.tree[id].span);
        let (of, key) = (text(of), text(key));
        let text = if is_item { format!("{of}.{asks}({key})") } else { format!("{of}[{key}]") };
        Some((Edit { span: self.tree[made].span, text }, is_item))
    }
}
