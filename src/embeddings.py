import hashlib
import math
import re
from typing import Any
import chromadb
from chromadb.api.types import Documents, Embeddings, EmbeddingFunction
import config


class HashEmbeddingFunction(EmbeddingFunction[Documents]):
    """Hash-based bag-of-words embedding function with L2 normalization."""

    def __init__(self, dim: int = config.EMBED_DIM) -> None:
        """Initialize hash embedding dimensions."""
        self.dim = dim

    @staticmethod
    def name() -> str:
        """Return identifier name for the embedding function."""
        return "hash"

    def get_config(self) -> dict[str, Any]:
        """Return serialized configuration dictionary."""
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(cfg: dict[str, Any]) -> "HashEmbeddingFunction":
        """Reconstruct hash embedding function from config."""
        return HashEmbeddingFunction(dim=cfg.get("dim", config.EMBED_DIM))

    def __call__(self, input: Documents) -> Embeddings:
        """Embed list of document texts into fixed-dimension hash vectors."""
        embeddings: list[list[float]] = []
        for text in input:
            tokens = re.findall(r"\w+", str(text).lower())
            bigrams = [
                f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)
            ]
            features = tokens + bigrams
            vec = [0.0] * self.dim
            for feat in features:
                h = hashlib.md5(feat.encode("utf-8")).hexdigest()
                bucket = int(h, 16) % self.dim
                sign = 1.0 if int(h[0], 16) % 2 == 0 else -1.0
                vec[bucket] += sign
            norm = math.sqrt(sum(x * x for x in vec))
            if norm > 0.0:
                vec = [x / norm for x in vec]
            embeddings.append(vec)
        return embeddings


def get_embedding_backend_name(fn: Any) -> str:
    """Return backend name suffix string for collections."""
    if isinstance(fn, HashEmbeddingFunction):
        return "hash"
    return "chroma_default"


_EMBED_FN_CACHE: dict[tuple[str, Any], EmbeddingFunction[Documents]] = {}


def get_embedding_function(
    backend: str = config.EMBEDDING_BACKEND,
) -> EmbeddingFunction[Documents]:
    """Return configured embedding function with graceful fallback to hash backend."""
    if backend == "hash":
        key = (backend, HashEmbeddingFunction)
        if key not in _EMBED_FN_CACHE:
            _EMBED_FN_CACHE[key] = HashEmbeddingFunction()
        return _EMBED_FN_CACHE[key]

    try:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        key = (backend, DefaultEmbeddingFunction)
        if key in _EMBED_FN_CACHE:
            return _EMBED_FN_CACHE[key]

        fn = DefaultEmbeddingFunction()
        # Verify model is available locally without network failure
        fn(["health check probe"])
        _EMBED_FN_CACHE[key] = fn
        return fn
    except Exception:
        return HashEmbeddingFunction()
