import time
from typing import Iterator


def stream_text(text: str, delay_s: float = 0.005) -> Iterator[str]:
    """Yield text chunks sequentially with brief cosmetic delay for UI streaming."""
    if not text:
        return

    # Chunk by words or short character clusters
    words = text.split(" ")
    for i, word in enumerate(words):
        chunk = word if i == len(words) - 1 else word + " "
        if delay_s > 0.0:
            time.sleep(delay_s)
        yield chunk


def stream_answer_chunks(text: str, delay_s: float = 0.005) -> Iterator[str]:
    """Yield answer text chunks for live Streamlit chat response streaming."""
    return stream_text(text, delay_s=delay_s)
