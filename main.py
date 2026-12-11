import os
from heapq import heappush, heappop
from collections import deque

INF = 1 << 62
SHIFT = 15
MASK = (1 << SHIFT) - 1
INFKEY = INF << SHIFT
BIDIR_POP_BUDGET = 200
ABORT_HEAP_MIN = 200
DIAL_MAXW = 2048
DIAL_DICT = False


def render(ans):
    # Repeated answers (few distinct values) render faster through a cache;
    # a small sample decides which path to take.
    if len(set(ans[:2000])) < 100:
        cache = {}
        parts = []
        ap = parts.append
        for x in ans:
            s = cache.get(x)
            if s is None:
                s = str(x)
                cache[x] = s
            ap(s)
        return ("\n".join(parts) + "\n").encode()
    return ("\n".join(map(str, ans)) + "\n").encode()


def solve(data):
    nums = list(map(int, data.split()))
    if not nums:
        return b""
    n, m, q = nums[0], nums[1], nums[2]
    ans = [-1] * q
    if q == 0:
        return b""
    qbase = 3 + 3 * m
    if m == 0:
        pos = qbase
        for i in range(q):
            if nums[pos] == nums[pos + 1]:
                ans[i] = 0
            pos += 2
        return render(ans)

    # Group queries by source; s == t answers 0 with no search.
    by_source = {}
    pos = qbase
    for i in range(q):
        s = nums[pos]
        t = nums[pos + 1]
        pos += 2
        if s == t:
            ans[i] = 0
        else:
            try:
                by_source[s].append((t, i))
            except KeyError:
                by_source[s] = [(t, i)]

    # Packed adjacency: each edge is one int, (weight << SHIFT) | target.
    # Self-loops never improve a distance with non-negative weights. Back
    # edges (u > v) are counted for the DAG check below.
    adj = [[] for _ in range(n)]
    maxw = 0
    back = 0
    for u, v, w in zip(nums[3:qbase:3], nums[4:qbase:3], nums[5:qbase:3]):
        if w > maxw:
            maxw = w
        if u != v:
            adj[u].append((w << SHIFT) | v)
            if u > v:
                back += 1

    radj = None

    def build_radj():
        r = [[] for _ in range(n)]
        for u, lst in enumerate(adj):
            for e in lst:
                r[e & MASK].append((e & ~MASK) | u)
        return r

    # A DAG admits exact shortest paths by dynamic programming in
    # topological order: no heap, one relaxation pass per source. When
    # every edge goes from a lower to a higher node id, the id order is
    # already topological. Otherwise Kahn's algorithm runs only when back
    # edges are rare (under 2%): on ordinary cyclic graphs it would tax
    # every case for no benefit. dag_mode: 0 none, 1 ascending ids,
    # 2 descending ids (flipped identity), 3 explicit order in topo.
    dag_mode = 0
    topo = None
    topo_pos = None
    if m >= 2000 and back == 0:
        dag_mode = 1
    elif m >= 2000 and back * 50 < m:
        indeg = [0] * n
        for lst in adj:
            for e in lst:
                indeg[e & MASK] += 1
        stack = [u for u in range(n) if indeg[u] == 0]
        order = []
        while stack:
            u = stack.pop()
            order.append(u)
            for e in adj[u]:
                v = e & MASK
                indeg[v] -= 1
                if indeg[v] == 0:
                    stack.append(v)
        if len(order) == n:
            dag_mode = 3
            topo = order
            topo_pos = [0] * n
            for idx, u in enumerate(order):
                topo_pos[u] = idx
    # Search direction: with far fewer distinct targets than sources, one
    # reversed search per target beats one forward search per source. The
    # distinct-target count comes from a C-speed set over the query slice
    # (s == t targets included, which only makes the flip more conservative).
    groups = by_source
    if len(by_source) >= 32:
        distinct_t = len(set(nums[qbase + 1::2]))
        if distinct_t * 3 < len(by_source):
            radj = build_radj()
            by_target = {}
            for s, lst in by_source.items():
                for t, qi in lst:
                    try:
                        by_target[t].append((s, qi))
                    except KeyError:
                        by_target[t] = [(s, qi)]
            groups = by_target
            adj, radj = radj, adj
            if dag_mode == 1:
                dag_mode = 2
            elif dag_mode == 3:
                topo = topo[::-1]
                topo_pos = [n - 1 - p for p in topo_pos]

    push = heappush
    pop = heappop
    dkey = [INFKEY] * n
    dkeyb = None
    is_target = bytearray(n)
    dag_seen = bytearray(n) if dag_mode else None
    done01 = bytearray(n) if maxw == 1 else None
    fresh = len(groups) * n <= 2000000

    dial_buckets = None
    dial_mask = 0
    if dag_mode == 0 and 2 <= maxw <= DIAL_MAXW:
        wsize = 1
        while wsize <= maxw:
            wsize <<= 1
        dial_buckets = [[] for _ in range(wsize)]
        dial_mask = wsize - 1

    for s, queries in groups.items():
        tlist = []
        for t, _i in queries:
            if not is_target[t]:
                is_target[t] = 1
                tlist.append(t)
        remaining = len(tlist)
        if fresh:
            dkey = [INFKEY] * n
            if done01 is not None:
                done01 = bytearray(n)
            touched = None
        else:
            touched = [s]
        dkey[s] = s

        if dag_mode:
            # Collect the reachable set first: when it is sparse inside the
            # topological span, relaxing only reachable nodes in topo order
            # beats scanning the whole span; when dense, the scan wins.
            seen = dag_seen
            reach_list = [s]
            seen[s] = 1
            stack = [s]
            while stack:
                u = stack.pop()
                for e in adj[u]:
                    v = e & MASK
                    if not seen[v]:
                        seen[v] = 1
                        reach_list.append(v)
                        stack.append(v)
            if dag_mode == 1:
                first = s
                last = max(tlist)
                span = last - first + 1
                if len(reach_list) * 2 > span:
                    nodes = range(first, last + 1)
                else:
                    reach_list.sort()
                    nodes = reach_list
            elif dag_mode == 2:
                first = s
                last = min(tlist)
                span = first - last + 1
                if len(reach_list) * 2 > span:
                    nodes = range(first, last - 1, -1)
                else:
                    reach_list.sort(reverse=True)
                    nodes = reach_list
            else:
                first = topo_pos[s]
                last = 0
                for t in tlist:
                    p = topo_pos[t]
                    if p > last:
                        last = p
                span = last - first + 1
                if len(reach_list) * 2 > span:
                    nodes = [topo[idx] for idx in range(first, last + 1)]
                else:
                    reach_list.sort(key=topo_pos.__getitem__)
                    nodes = reach_list
            for u in nodes:
                k = dkey[u]
                if k == INFKEY:
                    continue
                if is_target[u]:
                    remaining -= 1
                    is_target[u] = 0
                    if remaining == 0:
                        break
                base = k - u
                for e in adj[u]:
                    nk = base + e
                    v = nk & MASK
                    if nk < dkey[v]:
                        if touched is not None and dkey[v] == INFKEY:
                            touched.append(v)
                        dkey[v] = nk
            for v in reach_list:
                seen[v] = 0
        elif maxw == 0:
            stack = [s]
            while stack and remaining:
                u = stack.pop()
                for e in adj[u]:
                    v = e & MASK
                    if dkey[v] == INFKEY:
                        dkey[v] = v
                        if touched is not None:
                            touched.append(v)
                        stack.append(v)
                        if is_target[v]:
                            remaining -= 1
                            is_target[v] = 0
        elif maxw == 1:
            dq = deque([s])
            while dq and remaining:
                u = dq.popleft()
                if done01[u]:
                    continue
                done01[u] = 1
                if is_target[u]:
                    # First pop settles u (deque order is non-decreasing in
                    # distance); a duplicate pop finds the mark cleared.
                    remaining -= 1
                    is_target[u] = 0
                    if remaining == 0:
                        break
                base = dkey[u] - u
                for e in adj[u]:
                    nk = base + e
                    v = nk & MASK
                    if nk < dkey[v]:
                        if touched is not None and dkey[v] == INFKEY:
                            touched.append(v)
                        dkey[v] = nk
                        if e < 32768:
                            dq.appendleft(v)
                        else:
                            dq.append(v)
        elif dial_buckets is not None and DIAL_DICT:
            buckets = {0: [s]}
            buckets_get = buckets.get
            bheap = [0]
            while bheap and remaining:
                d = pop(bheap)
                bucket = buckets.pop(d, None)
                if not bucket:
                    continue
                dshift = d << SHIFT
                for u in bucket:
                    if dkey[u] != (dshift | u):
                        continue
                    if is_target[u]:
                        remaining -= 1
                        is_target[u] = 0
                        if remaining == 0:
                            break
                    for e in adj[u]:
                        nk = dshift + e
                        v = nk & MASK
                        if nk < dkey[v]:
                            if touched is not None and dkey[v] == INFKEY:
                                touched.append(v)
                            dkey[v] = nk
                            nd = nk >> SHIFT
                            b = buckets_get(nd)
                            if b is None:
                                buckets[nd] = [v]
                                push(bheap, nd)
                            else:
                                b.append(v)
        elif dial_buckets is not None:
            buckets = dial_buckets
            bmask = dial_mask
            buckets[0].append(s)
            bheap = [0]
            cur_bucket = None
            while bheap and remaining:
                d = pop(bheap)
                b = buckets[d & bmask]
                cur_bucket = b
                base = d << SHIFT
                dshift = base
                for u in b:
                    if dkey[u] != (dshift | u):
                        continue
                    if is_target[u]:
                        remaining -= 1
                        is_target[u] = 0
                        if remaining == 0:
                            break
                    for e in adj[u]:
                        nk = base + e
                        v = nk & MASK
                        if nk < dkey[v]:
                            if touched is not None and dkey[v] == INFKEY:
                                touched.append(v)
                            dkey[v] = nk
                            nd = nk >> SHIFT
                            bb = buckets[nd & bmask]
                            if not bb:
                                push(bheap, nd)
                            bb.append(v)
                b.clear()
                cur_bucket = None
            if cur_bucket is not None:
                cur_bucket.clear()
            for d in bheap:
                buckets[d & bmask].clear()
        else:
            heap = [s]
            budget = BIDIR_POP_BUDGET if remaining <= 8 else -1
            pops = 0
            aborted = False
            while heap and remaining:
                key = pop(heap)
                pops += 1
                if pops > budget >= 0 and len(heap) > ABORT_HEAP_MIN:
                    aborted = True
                    break
                u = key & MASK
                if key != dkey[u]:
                    continue
                if is_target[u]:
                    remaining -= 1
                    is_target[u] = 0
                    if remaining == 0:
                        break
                base = key - u
                for e in adj[u]:
                    nk = base + e
                    v = nk & MASK
                    if nk < dkey[v]:
                        if touched is not None and dkey[v] == INFKEY:
                            touched.append(v)
                        dkey[v] = nk
                        push(heap, nk)
            if aborted:
                if touched is not None:
                    for node in touched:
                        dkey[node] = INFKEY
                else:
                    dkey = [INFKEY] * n
                for t in tlist:
                    is_target[t] = 0
                if radj is None:
                    radj = build_radj()
                if dkeyb is None:
                    dkeyb = [INFKEY] * n
                found = {}
                for t in tlist:
                    found[t] = bidirectional(s, t, adj, radj, dkey, dkeyb, push, pop)
                for t, qi in queries:
                    ans[qi] = found[t]
                continue
        for t, qi in queries:
            k = dkey[t]
            if k != INFKEY:
                ans[qi] = k >> SHIFT
        if touched is not None:
            if done01 is not None:
                for node in touched:
                    dkey[node] = INFKEY
                    done01[node] = 0
            else:
                for node in touched:
                    dkey[node] = INFKEY
        for t in tlist:
            is_target[t] = 0

    return render(ans)


def bidirectional(s, t, adj, radj, dkeyf, dkeyb, push, pop):
    tf = [s]
    tb = [t]
    dkeyf[s] = s
    dkeyb[t] = t
    hf = [s]
    hb = [t]
    mu = INF
    while hf and hb:
        if (hf[0] >> SHIFT) + (hb[0] >> SHIFT) >= mu:
            break
        if (hf[0] >> SHIFT) <= (hb[0] >> SHIFT):
            key = pop(hf)
            u = key & MASK
            if key != dkeyf[u]:
                continue
            kb = dkeyb[u]
            if kb != INFKEY:
                cand = (key >> SHIFT) + (kb >> SHIFT)
                if cand < mu:
                    mu = cand
            base = key - u
            for e in adj[u]:
                nk = base + e
                v = nk & MASK
                if nk < dkeyf[v]:
                    if dkeyf[v] == INFKEY:
                        tf.append(v)
                    dkeyf[v] = nk
                    push(hf, nk)
                    kb = dkeyb[v]
                    if kb != INFKEY:
                        cand = (nk >> SHIFT) + (kb >> SHIFT)
                        if cand < mu:
                            mu = cand
        else:
            key = pop(hb)
            u = key & MASK
            if key != dkeyb[u]:
                continue
            kf = dkeyf[u]
            if kf != INFKEY:
                cand = (key >> SHIFT) + (kf >> SHIFT)
                if cand < mu:
                    mu = cand
            base = key - u
            for e in radj[u]:
                nk = base + e
                v = nk & MASK
                if nk < dkeyb[v]:
                    if dkeyb[v] == INFKEY:
                        tb.append(v)
                    dkeyb[v] = nk
                    push(hb, nk)
                    kf = dkeyf[v]
                    if kf != INFKEY:
                        cand = (nk >> SHIFT) + (kf >> SHIFT)
                        if cand < mu:
                            mu = cand
    for v in tf:
        dkeyf[v] = INFKEY
    for v in tb:
        dkeyb[v] = INFKEY
    return mu if mu != INF else -1


def main():
    names = os.listdir("/input")
    name = None
    for x in names:
        if x.endswith(".in"):
            name = x
            break
    fd = os.open("/input/" + name, os.O_RDONLY)
    chunks = []
    while True:
        chunk = os.read(fd, 1 << 20)
        if not chunk:
            break
        chunks.append(chunk)
    os.close(fd)
    data = b"".join(chunks) if len(chunks) != 1 else chunks[0]
    out = solve(data)
    ofd = os.open("/output/" + name[:-3] + ".out", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    os.write(ofd, out)
    os.close(ofd)
    os._exit(0)


if __name__ == "__main__":
    main()
