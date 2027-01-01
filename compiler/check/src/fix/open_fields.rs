use types::Type;
use types::syntax::{self as ast, ExprKind, Name};

use crate::context::FnCx;
use declare::class::open_fields::{OpenField, Owner};

impl FnCx<'_, '_> {
    fn open_field_at(&mut self, id: ast::ExprId) -> Option<(Owner, Name)> {
        let (of, name) = match &self.exprs[id].kind {
            ExprKind::Attribute(of, name) => (of, name),
            ExprKind::Name(name) if !self.names.contains_key(name) => {
                return self.module_value(name).map(|at| (Owner::Module(at), name.clone()));
            }
            _ => return None,
        };
        let errors = self.world.errors.len();
        let made = self.expr(*of);
        self.world.errors.truncate(errors);
        let owner = Owner::Class(self.of(made.ok()?).class()?);
        let is_it = |open: &OpenField| open.owner == owner && open.name == *name;
        self.world.open_fields.iter().any(is_it).then(|| (owner, name.clone()))
    }

    pub(crate) fn quiet_type(&mut self, id: ast::ExprId) -> Type {
        let errors = self.world.errors.len();
        let made = self.expr(id);
        self.world.errors.truncate(errors);
        made.map_or(Type::Unknown, |made| self.of(made))
    }

    fn part_called(&self, id: ast::ExprId) -> Option<(ast::ExprId, &'static str, Vec<ast::ExprId>)> {
        let ExprKind::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        let ExprKind::Attribute(of, name) = &self.exprs[call.callee].kind else {
            return None;
        };
        let class = match &**name {
            "append" => "list",
            "add" => "set",
            _ => return None,
        };
        (call.args.len() == 1).then(|| (*of, class, call.args.clone()))
    }

    fn part_given(&self, stmt: &ast::Stmt) -> Option<(ast::ExprId, &'static str, Vec<ast::ExprId>)> {
        match &stmt.kind {
            ast::StmtKind::Assign(targets, value) => match (&targets[..], &self.exprs[targets[0]].kind) {
                ([_], ExprKind::Subscript(of, key)) => Some((*of, "dict", vec![*key, *value])),
                ([target], _) if !self.is_empty_display(*value) => Some((*target, "", vec![*value])),
                _ => None,
            },
            ast::StmtKind::Expr(id) => self.part_called(*id),
            _ => None,
        }
    }

    pub(crate) fn shows_field(&mut self, stmt: &ast::Stmt) {
        if self.world.open_fields.is_empty() || !self.scope.in_program() {
            return;
        }
        let Some((at, class, parts)) = self.part_given(stmt) else {
            return;
        };
        let Some((owner, name)) = self.open_field_at(at) else {
            return;
        };
        let kinds: Vec<Type> = parts.iter().map(|part| self.quiet_type(*part).plain().clone()).collect();
        let is_open = |kind: &Type| kind.is_unknown() || !class.is_empty() && self.world.is_any(kind);
        if kinds.iter().any(is_open) {
            return;
        }
        let kind = match self.world.library_class(class) {
            Some(decl) => self.world.class_type(decl, kinds),
            None => kinds.first().cloned().unwrap_or(Type::Unknown),
        };
        self.world.field_shows(owner, &name, kind);
    }
}
