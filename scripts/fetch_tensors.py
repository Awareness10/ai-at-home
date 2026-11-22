#!/usr/bin/env python3
"""Download selected tensors from a remote .safetensors file with HTTP range requests.

    fetch_tensors.py <url> <out.safetensors> <tensor name> [<tensor name> ...]

Reads the header (first 8 bytes = header length, then JSON), fetches only the byte ranges of the named
tensors and writes them as a new, valid safetensors file. Also writes model.safetensors.index.json next
to it, mapping the tensors to that file. Used by make-drafter.sh to get Inkling's unembedding (0.9 GB)
out of the 19.5 GB checkpoint.
"""
import json
import os
import struct
import sys
import urllib.request


def get_range(url, start, end):
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = r.read()
    if len(data) != end - start + 1:
        raise RuntimeError(f"range {start}-{end}: got {len(data)} bytes (server ignored the Range header?)")
    return data


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    url, out, names = sys.argv[1], sys.argv[2], sys.argv[3:]
    n = struct.unpack("<Q", get_range(url, 0, 7))[0]
    header = json.loads(get_range(url, 8, 8 + n - 1))
    entries, blobs, offset = {}, [], 0
    for name in names:
        meta = header[name]
        a, b = meta["data_offsets"]
        print(f"{name}: {meta['dtype']} {meta['shape']} ({(b - a) / 1e9:.2f} GB)", flush=True)
        data = get_range(url, 8 + n + a, 8 + n + b - 1)
        entries[name] = {"dtype": meta["dtype"], "shape": meta["shape"], "data_offsets": [offset, offset + len(data)]}
        offset += len(data)
        blobs.append(data)
    head = json.dumps(entries).encode()
    head += b" " * (-len(head) % 8)
    with open(out, "wb") as f:
        f.write(struct.pack("<Q", len(head)))
        f.write(head)
        for blob in blobs:
            f.write(blob)
    index = {"metadata": {}, "weight_map": {name: os.path.basename(out) for name in names}}
    with open(os.path.join(os.path.dirname(os.path.abspath(out)), "model.safetensors.index.json"), "w") as f:
        json.dump(index, f)


if __name__ == "__main__":
    main()
