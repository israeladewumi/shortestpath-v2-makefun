import os
from heapq import heappush, heappop
from collections import deque

INF = 1 << 62
SHIFT = 15
MASK = (1 << SHIFT) - 1
INFKEY = INF << SHIFT
BIDIR_POP_BUDGET = 700
DIAL_MAXW = 32768


def solve(data):
    it = map(int, data.split())
    try:
        n = next(it)
        m = next(it)
        q = next(it)
    except StopIteration:
        return b""
    ans = [-1] * q
    if q == 0:
        return b""
    adj = [[] for _ in range(n)]
    maxw = 0
    if m:
        left = m
        for u, v, w in zip(it, it, it):
            if w > maxw:
                maxw = w
            if u != v:
                adj[u].append((w << SHIFT) | v)
            left -= 1
            if left == 0:
                break
    if m == 0:
        i = 0
        for s, t in zip(it, it):
            if s == t:
                ans[i] = 0
            i += 1
        return ("\n".join(map(str, ans)) + "\n").encode()

    # Group queries by source; s == t answers 0 with no search. A bytearray
    # marks distinct targets so the search direction can flip when targets
    # are fewer than sources.
    by_source = {}
    seen_t = bytearray(n)
    distinct_t = 0
    i = 0
    for s, t in zip(it, it):
        if s == t:
            ans[i] = 0
        else:
            try:
                by_source[s].append((t, i))
            except KeyError:
                by_source[s] = [(t, i)]
            if not seen_t[t]:
                seen_t[t] = 1
                distinct_t += 1
        i += 1

    radj = None

    def build_radj():
        r = [[] for _ in range(n)]
        for u, lst in enumerate(adj):
            for e in lst:
                r[e & MASK].append((e & ~MASK) | u)
        return r

    groups = by_source
    if distinct_t < len(by_source):
        # Fewer distinct targets than sources: search the reversed graph
        # once per target instead of once per source.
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

    push = heappush
    pop = heappop
    dkey = [INFKEY] * n
    dkeyb = None
    settled = bytearray(n)
    settledb = None
    is_target = bytearray(n)
    fresh = len(groups) * n <= 2000000

    dial_buckets = None
    dial_mask = 0
    if 2 <= maxw <= DIAL_MAXW:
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
            settled = bytearray(n)
            touched = None
        else:
            touched = [s]
        dkey[s] = s

        if maxw == 0:
            stack = [s]
            settled[s] = 1
            if is_target[s]:
                remaining -= 1
                is_target[s] = 0
            while stack and remaining:
                u = stack.pop()
                for e in adj[u]:
                    v = e & MASK
                    if not settled[v]:
                        settled[v] = 1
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
                if settled[u]:
                    continue
                settled[u] = 1
                if is_target[u]:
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
                for u in b:
                    if settled[u]:
                        continue
                    settled[u] = 1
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
            single = remaining == 1
            if single and n >= 2000:
                if radj is None:
                    radj = build_radj()
                if dkeyb is None:
                    dkeyb = [INFKEY] * n
                    settledb = bytearray(n)
                t = tlist[0]
                is_target[t] = 0
                dist = bidirectional(s, t, adj, radj, dkey, dkeyb, settled, settledb, push, pop)
                for _t, qi in queries:
                    ans[qi] = dist
                if touched is not None:
                    for node in touched:
                        dkey[node] = INFKEY
                        settled[node] = 0
                continue
            heap = [s]
            budget = BIDIR_POP_BUDGET if remaining <= 8 else -1
            pops = 0
            aborted = False
            while heap and remaining:
                key = pop(heap)
                pops += 1
                if pops > budget >= 0:
                    aborted = True
                    break
                u = key & MASK
                if settled[u]:
                    continue
                settled[u] = 1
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
                        settled[node] = 0
                else:
                    dkey = [INFKEY] * n
                    settled = bytearray(n)
                for t in tlist:
                    is_target[t] = 0
                if radj is None:
                    radj = build_radj()
                if dkeyb is None:
                    dkeyb = [INFKEY] * n
                    settledb = bytearray(n)
                found = {}
                for t in tlist:
                    found[t] = bidirectional(s, t, adj, radj, dkey, dkeyb, settled, settledb, push, pop)
                for t, qi in queries:
                    ans[qi] = found[t]
                continue
        for t, qi in queries:
            k = dkey[t]
            if k != INFKEY:
                ans[qi] = k >> SHIFT
        if touched is not None:
            for node in touched:
                dkey[node] = INFKEY
                settled[node] = 0
        for t in tlist:
            is_target[t] = 0

    return ("\n".join(map(str, ans)) + "\n").encode()


def bidirectional(s, t, adj, radj, dkeyf, dkeyb, setf, setb, push, pop):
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
            if setf[u]:
                continue
            setf[u] = 1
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
            if setb[u]:
                continue
            setb[u] = 1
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
        setf[v] = 0
    for v in tb:
        dkeyb[v] = INFKEY
        setb[v] = 0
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
