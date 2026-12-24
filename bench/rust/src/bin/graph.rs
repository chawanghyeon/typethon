use std::cmp::Reverse;
use std::collections::{BinaryHeap, VecDeque};

type Graph = Vec<Vec<(usize, i64)>>;

fn make_graph(n: usize, degree: usize, mut seed: i64) -> Graph {
    let mut graph = Vec::new();
    for node in 0..n {
        let mut edges = vec![((node + 1) % n, 100)];
        for _ in 0..degree {
            seed = (seed * 1103515245 + 12345) % 2147483648;
            let target = (seed / 8) as usize % n;
            seed = (seed * 1103515245 + 12345) % 2147483648;
            edges.push((target, seed / 64 % 100 + 1));
        }
        graph.push(edges);
    }
    graph
}

fn shortest_paths(graph: &Graph, start: usize) -> Vec<i64> {
    let mut distances = vec![i64::MAX; graph.len()];
    distances[start] = 0;
    let mut heap = BinaryHeap::new();
    heap.push(Reverse((0, start)));
    while let Some(Reverse((distance, node))) = heap.pop() {
        if distance > distances[node] {
            continue;
        }
        for &(target, weight) in &graph[node] {
            let candidate = distance + weight;
            if candidate < distances[target] {
                distances[target] = candidate;
                heap.push(Reverse((candidate, target)));
            }
        }
    }
    distances
}

fn count_hops(graph: &Graph, start: usize) -> Vec<i64> {
    let mut hops = vec![-1; graph.len()];
    hops[start] = 0;
    let mut queue = VecDeque::from([start]);
    while let Some(node) = queue.pop_front() {
        for &(target, _) in &graph[node] {
            if hops[target] == -1 {
                hops[target] = hops[node] + 1;
                queue.push_back(target);
            }
        }
    }
    hops
}

fn main() {
    let n_nodes = 5000;
    let graph = make_graph(n_nodes, 4, 9);
    let distances = shortest_paths(&graph, 0);
    let hops = count_hops(&graph, 0);
    println!("{} {}", distances.iter().sum::<i64>(), distances.iter().max().unwrap());
    println!("{} {}", hops.iter().sum::<i64>(), hops.iter().max().unwrap());
}
