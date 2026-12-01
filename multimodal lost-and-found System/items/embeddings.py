import logging
import sys
import threading
from io import BytesIO

logger = logging.getLogger(__name__)

_model = None
_model_lock = threading.Lock()
CLIP_MODEL_NAME = "clip-ViT-B-32"


def embeddings_enabled():
    return "test" not in sys.argv


def get_clip_model():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(CLIP_MODEL_NAME)
    return _model


def _as_list(vector):
    if hasattr(vector, "tolist"):
        vector = vector.tolist()
    return [float(value) for value in vector]


def embed_pil(image):
    vector = get_clip_model().encode(image)
    return _as_list(vector)


def embed_text(text):
    text = (text or "").strip()
    if not text:
        return None
    vector = get_clip_model().encode(text)
    return _as_list(vector)


def embed_image_file(image_file):
    from PIL import Image

    from items.ai import read_image_bytes

    data, _mime = read_image_bytes(image_file)
    if not data:
        return None
    image = Image.open(BytesIO(data)).convert("RGB")
    return embed_pil(image)


def report_text(report):
    parts = [report.title or "", report.description or ""]
    if report.ai_attributes:
        for key in (
            "category",
            "color",
            "brand",
            "material",
            "visible_text",
            "distinguishing_marks",
            "short_description",
        ):
            value = report.ai_attributes.get(key)
            if value:
                parts.append(str(value))
    return " ".join(part.strip() for part in parts if part and str(part).strip()).strip()


def embed_report(report):
    if not embeddings_enabled():
        return None
    try:
        if report.image:
            return embed_image_file(report.image)
        text = report_text(report)
        if not text:
            return None
        return embed_text(text)
    except Exception:
        logger.exception("Could not compute an embedding for report %s.", getattr(report, "pk", None))
        return None


def cosine_similarity(left, right):
    import numpy as np

    a = np.asarray(left, dtype=float)
    b = np.asarray(right, dtype=float)
    if a.shape != b.shape or a.size == 0:
        return 0.0
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)
