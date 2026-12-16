"""Mutation controls for the public 5x48x31, limit=13 case."""

from tools.learn.scheduling import Divergence, require_equal, run_project

FAULTS = {
    "count-only": "coverage", "wrong-offset": "address", "wrong-byte": "packing",
    "overshoot": "shape", "repeat": "duplicate", "drop": "coverage",
    "merge-plus-one": "merge", "bad-return": "partial",
}


def challenge(project, x, w, mode, tile):
    """Inject at the issue boundary, transport, or final reduction."""
    def faulty(rows, weights, limit, issue):
        if mode == "count-only":
            # Correct matrix and count, but no commands.
            return ([[sum(a*b for a,b in zip(row,col)) for col in weights]
                     for row in rows], 64)
        first = True
        def send(meta, words):
            nonlocal first
            if not first:
                return issue(meta,words)
            first = False
            i,j,p,r,c,d,a,b,z = meta
            if mode == "wrong-offset":
                meta = i,j,p,r,c,d,a,b+1,z
            elif mode == "wrong-byte":
                words = list(words)
                words[0] = (words[0][0],words[0][1]^1)
            elif mode == "overshoot":
                meta = i,j,p,r,c,d+1,a,b,z
            elif mode == "repeat":
                issue(meta,words)
            elif mode == "drop":
                return [0]*(r*c)
            partial = issue(meta,words)
            if mode == "merge-plus-one":
                # Destroy the contribution of one K slice at the merge boundary.
                partial[0] += 1
            return partial
        return project(rows, weights, limit, send)

    def transport(shape, words):
        result, counts = tile(shape, words)
        if mode == "bad-return":
            result[0] ^= 1
        return result, counts
    run_project(faulty, x, w, 13, tile=transport, label=mode)


def check_controls(project, x, w, tile):
    caught = {}
    for mode, stage in FAULTS.items():
        try:
            challenge(project, x, w, mode, tile)
        except Divergence as error:
            require_equal(error.stage, stage, "wrong-stage", mode)
            caught[mode] = str(error)
        else:
            raise ValueError(f"漏检故障 {mode}")
    return caught
