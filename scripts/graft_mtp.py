#!/usr/bin/env python3
"""Replace the MTP layer (blk.40.*) of a Qwen4-35B-A3B GGUF with the one from another GGUF of the same layout.

    graft_mtp.py <local.gguf> <donor url or path>

OS-Software's heretic v2 files (2026-12-06) are unsloth's original release (85a51187) with 49 tensors edited;
the MTP layer and the header are untouched, so they still carry the MTP from before Qwen's 2026-12-07 update
(unsloth measured 2.51 -> 3.07 accepted tokens per step with 3 drafts). unsloth's updated files have the same
header byte for byte, so the new MTP is a byte splice: fetch blk.40's byte range from the donor and write it in
place. Refuses unless the two headers are identical and blk.40's tensors are one contiguous range; prints the
sha256 of the range before and after. Plain Python, no dependencies; reads the first 64 MiB (the header) and the MTP range of each file.
"""
import hashlib
import os
import struct
import sys
import urllib.request

FIX = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
CH = 64 << 20


def read(src, a, b):
    """bytes [a, b) of a local path or URL"""
    if not src.startswith("http"):
        with open(src, "rb") as f:
            f.seek(a)
            return f.read(b - a)
    req = urllib.request.Request(src, headers={"Range": f"bytes={a}-{b - 1}", "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=600) as r:
        if r.status != 206:
            sys.exit(f"{src}: server ignored the byte range (HTTP {r.status})")
        data = r.read()
    if len(data) != b - a:
        sys.exit(f"{src}: expected {b - a} bytes, got {len(data)}")
    return data


def header(b):
    """(header end, MTP start, MTP end) from the first bytes of a GGUF"""
    def skip(p, t):
        if t in FIX:
            return p + FIX[t]
        if t == 8:
            return p + 8 + struct.unpack_from("<Q", b, p)[0]
        et, n = struct.unpack_from("<IQ", b, p)
        p += 12
        if et in FIX:
            return p + n * FIX[et]
        for _ in range(n):
            p = skip(p, et)
        return p

    assert b[:4] == b"GGUF", "not a GGUF file"
    _, nt, nkv = struct.unpack_from("<IQQ", b, 4)
    p, align, tensors = 24, 32, []
    for _ in range(nkv):
        kl = struct.unpack_from("<Q", b, p)[0]
        key = b[p + 8:p + 8 + kl]
        t = struct.unpack_from("<I", b, p + 8 + kl)[0]
        p += 12 + kl
        if key == b"general.alignment":
            align = struct.unpack_from("<I", b, p)[0]
        p = skip(p, t)
    for _ in range(nt):
        nl = struct.unpack_from("<Q", b, p)[0]
        name = b[p + 8:p + 8 + nl]
        p += 8 + nl
        nd = struct.unpack_from("<I", b, p)[0]
        p += 8 + 8 * nd
        tensors.append((struct.unpack_from("<Q", b, p)[0], name))
        p += 8
    tensors.sort()
    data = p + (-p) % align
    mtp = [i for i, (_, n) in enumerate(tensors) if n.startswith(b"blk.40.")]
    if not mtp:
        sys.exit("no blk.40 tensors")
    if mtp != list(range(mtp[0], mtp[-1] + 1)):
        sys.exit("blk.40 tensors are not contiguous; refusing")
    end = data + tensors[mtp[-1] + 1][0] if mtp[-1] + 1 < len(tensors) else None
    return p, data + tensors[mtp[0]][0], end


def sha(src, a, b):
    h = hashlib.sha256()
    while a < b:
        n = min(CH, b - a)
        h.update(read(src, a, a + n))
        a += n
    return h.hexdigest()


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    local, donor = sys.argv[1], sys.argv[2]
    size = os.path.getsize(local)
    head = read(local, 0, min(CH, size))
    hend, lo, hi = header(head)
    hi = hi or size
    if read(donor, 0, hend) != head[:hend]:
        sys.exit("headers differ: the donor has another tensor layout; refusing")
    before = sha(local, lo, hi)
    new = read(donor, lo, hi)
    after = hashlib.sha256(new).hexdigest()
    print(f"MTP range {lo}..{hi} ({(hi - lo) / 1e6:.1f} MB)\n  before {before}\n  donor  {after}")
    if before == after:
        print("already the donor's MTP; nothing to do")
        return
    with open(local, "r+b") as f:
        f.seek(lo)
        f.write(new)
        f.flush()
        os.fsync(f.fileno())
    if sha(local, lo, hi) != after:
        sys.exit("read-back check failed")
    print("  grafted and verified")


if __name__ == "__main__":
    main()
