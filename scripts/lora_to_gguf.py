#!/usr/bin/env python3
"""Turn an attention-only PEFT LoRA for Qwen4-35B-A3B into a GGUF adapter for llama-server --lora.

    scripts/.venv/bin/python scripts/lora_to_gguf.py ADAPTER_DIR OUT.gguf

llama.cpp's convert_lora_to_gguf.py needs torch and the base model's tokenizer. Here the tensors only get other
names: these layers have the same shapes in our GGUF.
"""
import json, re, struct, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "llama.cpp/gguf-py"))
from gguf import GGUFWriter  # noqa: E402

NAMES = {"q_proj": "attn_q", "k_proj": "attn_k", "v_proj": "attn_v", "o_proj": "attn_output"}

folder, out = Path(sys.argv[1]), sys.argv[2]
config = json.loads((folder / "adapter_config.json").read_text())
assert not config["use_dora"] and not config["use_rslora"] and not config["alpha_pattern"], "unsupported LoRA type"
data = (folder / "adapter_model.safetensors").read_bytes()
size = struct.unpack("<Q", data[:8])[0]
header = json.loads(data[8:8 + size])

writer = GGUFWriter(out, "qwen4exp")
writer.add_type("adapter")
writer.add_string("adapter.type", "lora")
writer.add_float32("adapter.lora.alpha", float(config["lora_alpha"]))
for name, info in sorted(header.items()):
    if name == "__metadata__":
        continue
    layer, projection, side = re.search(r"layers\.(\d+)\.self_attn\.(\w+)\.lora_([AB])\.weight$", name).groups()
    assert info["dtype"] == "F32", name
    start, end = info["data_offsets"]
    tensor = np.frombuffer(data[8 + size + start:8 + size + end], np.float32).reshape(info["shape"])
    writer.add_tensor(f"blk.{layer}.{NAMES[projection]}.weight.lora_{side.lower()}", tensor)
writer.write_header_to_file()
writer.write_kv_data_to_file()
writer.write_tensors_to_file()
writer.close()
