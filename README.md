# Shortest Path Blitz: Fastest Solver Wins

[![Bounty](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6.svg)](https://make.fun/bounties/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)
[![Rank](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/israeladewumi/shortestpath-v2-makefun/rank.svg)](https://make.fun/bounties/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)
[![Reward](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/israeladewumi/shortestpath-v2-makefun/reward.svg)](https://make.fun/bounties/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)

A Python 3.13 entry for the make.fun Shortest Path Blitz bounty. It reads one
case from `/input/<id>.in` (directed graph, non-negative integer weights up to
10^12, and up to 50,000 queries) and writes the exact shortest-path distance
for every query to `/output/<id>.out`, or -1 when the target is unreachable.

## How it works

- Input is parsed in one C-speed pass (`map(int, data.split())`); queries are
  grouped by source, and `s == t` queries answer 0 without a search. When
  distinct targets are far fewer than sources, the search direction flips:
  one reversed search per target instead of one forward search per source.
- Edges are packed into single integers, `(weight << 15) | target`, in a
  list-of-lists adjacency. Self-loops are dropped (they can never improve a
  distance with non-negative weights), and back edges are counted during the
  build for the DAG check.
- Distances are stored pre-shifted as packed heap keys, `(dist << 15) | node`,
  so a relaxation is one addition and one comparison against the stored key.
- One multi-target Dijkstra runs per distinct source and stops as soon as
  every target of that source is settled. With few sources the distance array
  is rebuilt fresh (a C-speed fill); with many sources only touched nodes are
  reset, so small components never pay for the whole node set.
- The priority queue adapts to the weight regime: a plain reachability walk
  when every weight is 0, 0-1 BFS with a deque when weights are 0 or 1, a
  circular bucket queue (Dial-style, power-of-two buckets with a heap of live
  bucket distances) when the largest weight is at most 2048, and a packed-key
  binary heap otherwise.
- Few-target sources start on the plain search under a fixed heap-pop budget
  with a frontier-size condition. If the budget runs out while the frontier
  is still large, the source switches to bidirectional Dijkstra (the reverse
  graph is built lazily, once), expanding the smaller frontier at each step.
  The budget counts pops, never time, so output is identical on every run.
- A DAG admits exact shortest paths by dynamic programming in topological
  order. When every edge goes from a lower to a higher node id, the id order
  is already topological; otherwise Kahn's algorithm runs only when back
  edges are rare. The DP collects each source's reachable set first and
  relaxes only reachable nodes in topo order when that set is sparse inside
  the topological span, scanning the span directly when it is dense.
- Answers render through a string cache when few distinct values repeat, and
  through a plain join otherwise. Output goes through `os.write` and the
  process exits with `os._exit` to skip interpreter teardown.

All arithmetic is exact Python integers; answers past 2^53 stay precise.

## Run

```
python3.13 main.py
```

The program takes no arguments: it reads the single case in `/input` and
writes the matching file in `/output`.

## License

MIT. See [LICENSE](LICENSE).
