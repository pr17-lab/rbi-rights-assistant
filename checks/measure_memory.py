"""Peak memory of the whole process while embedding with bge-small. Linux only.

Expects the model files in /model and runs from the project root.
MB here means 1024 * 1024 bytes.
"""

import json
from pathlib import Path

from fastembed import TextEmbedding

BATCH_SIZE = 4
PREFIX = "Represent this sentence for searching relevant passages: "


def peak_mb():
    """Highest RAM this process has used so far (VmHWM is in kB)."""
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM"):
            return round(int(line.split()[1]) / 1024, 1)


model = TextEmbedding("BAAI/bge-small-en-v1.5", specific_model_path="/model", threads=1)
print("imports + model load:", peak_mb(), "MB")

list(model.embed([PREFIX + "Can my bank charge me for closing a credit card?"]))
print("after 1 question:", peak_mb(), "MB")

# The 50 longest chunks: long text needs the most memory.
with open("data/processed/kyc_2026-11-27.jsonl", encoding="utf-8") as f:
    texts = [json.loads(line)["embed_text"] for line in f]
texts = sorted(texts, key=len, reverse=True)[:50]
vectors = list(model.embed(texts, batch_size=BATCH_SIZE))
assert len(vectors) == 50
print("after 50 chunks:", peak_mb(), "MB, batch size", BATCH_SIZE)
