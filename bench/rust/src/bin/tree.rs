use std::cmp::Ordering;

struct Node {
    key: i64,
    value: i64,
    left: Option<Box<Node>>,
    right: Option<Box<Node>>,
}

impl Node {
    fn new(key: i64, value: i64) -> Self {
        Node { key, value, left: None, right: None }
    }

    fn insert(&mut self, key: i64, value: i64) {
        let child = match key.cmp(&self.key) {
            Ordering::Less => &mut self.left,
            Ordering::Greater => &mut self.right,
            Ordering::Equal => {
                self.value = value;
                return;
            }
        };
        match child {
            Some(node) => node.insert(key, value),
            None => *child = Some(Box::new(Node::new(key, value))),
        }
    }

    fn contains(&self, key: i64) -> bool {
        match key.cmp(&self.key) {
            Ordering::Equal => true,
            Ordering::Less => self.left.as_ref().is_some_and(|node| node.contains(key)),
            Ordering::Greater => self.right.as_ref().is_some_and(|node| node.contains(key)),
        }
    }

    fn total(&self) -> i64 {
        let left = self.left.as_ref().map_or(0, |node| node.total());
        let right = self.right.as_ref().map_or(0, |node| node.total());
        self.value + left + right
    }

    fn depth(&self) -> i64 {
        let left = self.left.as_ref().map_or(0, |node| node.depth());
        let right = self.right.as_ref().map_or(0, |node| node.depth());
        left.max(right) + 1
    }
}

fn build(n: i64, mut seed: i64) -> Node {
    let mut root = Node::new(seed, 0);
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        root.insert(seed, i % 1000);
    }
    root
}

fn count_found(root: &Node, n: i64, mut seed: i64) -> i64 {
    let mut found = 0;
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        if root.contains(seed + i % 2) {
            found += 1;
        }
    }
    found
}

fn main() {
    let n_keys = 10000;
    let root = build(n_keys, 42);
    println!("{} {} {}", root.total(), root.depth(), count_found(&root, n_keys, 42));
}
