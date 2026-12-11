"""The same MiniLM vectors and exact inner-product search, without PyTorch."""

import hashlib
import json
from pathlib import Path

import numpy as np


class Encoder:
    def __init__(self, folder):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(folder / "encoder.onnx"), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts, **_):
        encoded = self.tokenizer.encode_batch(texts)
        values = {"input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                  "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                  "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64)}
        output = self.session.run(None, {key: value for key, value in values.items() if key in self.inputs})[0]
        if output.ndim == 3:
            mask = values["attention_mask"][..., None]
            output = (output * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
        return (output / np.maximum(np.linalg.norm(output, axis=1, keepdims=True), 1e-12)).astype("float32")


class ExactIndex:
    def __init__(self, vectors):
        self.vectors = vectors

    def search(self, queries, count):
        scores = queries @ self.vectors.T
        ids = np.argsort(-scores, axis=1, kind="stable")[:, :count]
        return np.take_along_axis(scores, ids, axis=1), ids


def build_retriever():
    folder = Path(__file__).resolve().parent / "models"
    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    for name in ("passages.json", "vectors.npz", "tokenizer.json"):
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != metadata["sha256"][name]:
            raise ValueError("Prepared guidance assets changed; rebuild the index before deploying.")
    passages = json.loads((folder / "passages.json").read_text(encoding="utf-8"))
    with np.load(folder / "vectors.npz", allow_pickle=False) as saved:
        vectors = saved["vectors"].copy()
    if vectors.shape != (len(passages), 384) or vectors.dtype != np.float32 or not np.isfinite(vectors).all():
        raise ValueError("The prepared guidance index is invalid.")
    return Encoder(folder), ExactIndex(vectors), passages
