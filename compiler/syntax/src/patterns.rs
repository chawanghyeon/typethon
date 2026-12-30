use ruff_python_ast as py;

use crate::Reader;
use crate::tree::{Case, ExprKind, Literal, Pattern, PatternKind};

impl Reader<'_> {
    pub(crate) fn case(&mut self, case: &py::MatchCase) -> Case {
        Case {
            pattern: self.pattern(&case.pattern),
            guard: case.guard.as_ref().map(|g| self.expr(g)),
            body: self.block(&case.body),
            span: self.span(case),
        }
    }

    fn patterns(&mut self, patterns: &[py::Pattern]) -> Vec<Pattern> {
        patterns.iter().map(|p| self.pattern(p)).collect()
    }

    fn pattern(&mut self, pattern: &py::Pattern) -> Pattern {
        let named =
            |reader: &Self, name: &Option<py::Identifier>| name.as_ref().map(|n| reader.name(n.as_str()));
        let span = self.span(pattern);
        let kind = match pattern {
            py::Pattern::MatchValue(p) => PatternKind::Value(self.expr(&p.value)),
            py::Pattern::MatchSingleton(p) => {
                let value = match p.value {
                    py::Singleton::None => Literal::None,
                    py::Singleton::True => Literal::Bool(true),
                    py::Singleton::False => Literal::Bool(false),
                };
                PatternKind::Value(self.exprs.add(ExprKind::Literal(value), span))
            }
            py::Pattern::MatchSequence(p) => PatternKind::Sequence(self.patterns(&p.patterns)),
            py::Pattern::MatchMapping(p) => {
                let keys = self.exprs(&p.keys);
                let values = self.patterns(&p.patterns);
                PatternKind::Mapping(keys.into_iter().zip(values).collect(), named(self, &p.rest))
            }
            py::Pattern::MatchClass(p) => self.class_pattern(p),
            py::Pattern::MatchStar(p) => PatternKind::Star(named(self, &p.name)),
            py::Pattern::MatchAs(p) => {
                let inner = p.pattern.as_ref().map(|inner| Box::new(self.pattern(inner)));
                PatternKind::Capture(named(self, &p.name), inner)
            }
            py::Pattern::MatchOr(p) => PatternKind::Or(self.patterns(&p.patterns)),
        };
        Pattern { kind, span }
    }

    fn class_pattern(&mut self, p: &py::PatternMatchClass) -> PatternKind {
        let class = self.expr(&p.cls);
        let args = self.patterns(&p.arguments.patterns);
        let mut named = Vec::new();
        for keyword in &p.arguments.keywords {
            named.push((self.name(keyword.attr.as_str()), self.pattern(&keyword.pattern)));
        }
        PatternKind::Class { class, args, named }
    }
}
