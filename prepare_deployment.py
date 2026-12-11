"""Prepare public knowledge/model assets using the notebook environment, once."""

import hashlib
import json
import shutil
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from huggingface_hub import hf_hub_download
from sentence_transformers import SentenceTransformer

from engine import EMBEDDING_MODEL, ROOT, chunk_passages, load_passages


def prepare():
    folder = ROOT / "models"
    folder.mkdir(exist_ok=True)
    model = SentenceTransformer(EMBEDDING_MODEL, local_files_only=True)
    chunks = chunk_passages(load_passages(), model.tokenizer, model.max_seq_length)
    texts = [f"{p['heading']}. {p['text']}" for p in chunks]
    fingerprint = hashlib.sha256(json.dumps({"model": EMBEDDING_MODEL, "max_length": model.max_seq_length,
                                           "texts": texts}, ensure_ascii=True).encode()).hexdigest()
    vectors = None
    cache = ROOT / ".cache" / "embeddings.npz"
    if cache.exists():
        with np.load(cache, allow_pickle=False) as saved:
            if str(saved["fingerprint"]) == fingerprint:
                vectors = saved["vectors"].copy()
    if vectors is None:
        vectors = model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False).astype("float32")
    assert vectors.shape == (len(chunks), 384) and np.isfinite(vectors).all()
    np.savez_compressed(folder / "vectors.npz", vectors=vectors)
    (folder / "passages.json").write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
    model.tokenizer.backend_tokenizer.save(str(folder / "tokenizer.json"))
    downloaded = hf_hub_download(EMBEDDING_MODEL, "onnx/model.onnx")
    shutil.copyfile(downloaded, folder / "encoder.onnx")
    card = Path(hf_hub_download(EMBEDDING_MODEL, "README.md")).read_text(encoding="utf-8")
    if "license: apache-2.0" not in card[:4000].lower():
        raise ValueError("Check the embedding model's redistribution licence.")
    (folder / "MODEL_CARD.txt").write_text(card, encoding="utf-8")
    with urlopen("https://www.apache.org/licenses/LICENSE-2.0.txt", timeout=20) as response:
        (folder / "LICENSE").write_bytes(response.read(100_000))
    hashes = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
              for name in ("encoder.onnx", "tokenizer.json", "passages.json", "vectors.npz")}
    (folder / "metadata.json").write_text(json.dumps({"model": EMBEDDING_MODEL, "max_length": 256,
        "dimensions": 384, "chunks": len(chunks), "sha256": hashes,
        "license": "Apache-2.0", "source": "https://huggingface.co/" + EMBEDDING_MODEL}, indent=2), encoding="utf-8")
    public = ROOT / "public"
    public.mkdir(exist_ok=True)
    for source, target in (("demo.html", "index.html"), ("theme.css", "theme.css"), ("onboarding.js", "onboarding.js")):
        shutil.copyfile(ROOT / source, public / target)
    shutil.copytree(ROOT / "assets", public / "assets", dirs_exist_ok=True)
    print(f"Prepared {len(chunks)} source windows and the same MiniLM model for CPU ONNX inference.")


if __name__ == "__main__":
    prepare()
