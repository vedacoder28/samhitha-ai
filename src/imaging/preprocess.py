"""Medical Scan Ingestion and Local Privacy De-identification Pipeline.

Handles DICOM/PNG/JPEG medical images, scrubs corner burnt-in demographic tags,
and formats arrays for deep learning and radiological inference using pure PIL & NumPy.
"""
from typing import Any, Optional, Union
import io
import numpy as np
from PIL import Image


# Standard ImageNet normalization parameters
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def load_image_to_numpy(image_input: Union[str, bytes, io.BytesIO, Any]) -> np.ndarray:
    """Load image input into a standard 3-channel uint8 numpy array [H, W, 3]."""
    if isinstance(image_input, (str, bytes, io.BytesIO)) or hasattr(image_input, "read"):
        if hasattr(image_input, "read"):
            image_input.seek(0)
            pil_img = Image.open(image_input)
        elif isinstance(image_input, bytes):
            pil_img = Image.open(io.BytesIO(image_input))
        else:
            pil_img = Image.open(image_input)
    elif isinstance(image_input, Image.Image):
        pil_img = image_input
    elif isinstance(image_input, np.ndarray):
        if image_input.ndim == 2:
            return np.stack([image_input] * 3, axis=-1).astype(np.uint8)
        return image_input.astype(np.uint8)
    else:
        raise ValueError(f"Unsupported image input type: {type(image_input)}")

    # Convert to RGB
    if pil_img.mode != "RGB":
        pil_img = pil_img.convert("RGB")

    return np.array(pil_img, dtype=np.uint8)


def scrub_scan_metadata(image_np: np.ndarray, margin_pct: float = 0.08) -> np.ndarray:
    """De-identify medical scan by masking extreme peripheral metadata corners.
    
    Hospital CT/MRI scans frequently carry burnt-in pixel text in the corners
    (Patient Name, MRN, Date of Birth, Hospital Station). This function zeros out
    the non-anatomical extreme corners to protect patient privacy on the local node.
    """
    clean_img = image_np.copy()
    h, w = clean_img.shape[:2]
    mh, mw = int(h * margin_pct), int(w * margin_pct)

    # Top-left and Top-right text boxes often hold patient MRN / Name
    clean_img[:mh, : int(w * 0.35)] = 0
    clean_img[:mh, int(w * 0.65) :] = 0
    # Bottom margins occasionally hold station / scanner serial
    clean_img[int(h * (1 - margin_pct)) :, : int(w * 0.35)] = 0
    clean_img[int(h * (1 - margin_pct)) :, int(w * 0.65) :] = 0

    return clean_img


def preprocess_for_inference(
    image_np: np.ndarray, target_size: tuple[int, int] = (224, 224)
) -> tuple[np.ndarray, np.ndarray]:
    """Transform raw scan into normalized float array (1, 3, 224, 224) and resized RGB array."""
    pil_img = Image.fromarray(image_np)
    resized_pil = pil_img.resize(target_size, Image.Resampling.BILINEAR)
    resized_np = np.array(resized_pil, dtype=np.uint8)

    # Normalize: (H, W, C) -> float [0, 1] -> standard ImageNet mean/std
    norm_img = (resized_np.astype(np.float32) / 255.0 - IMAGENET_MEAN) / IMAGENET_STD
    # Transpose to (1, 3, H, W)
    ch_first = np.transpose(norm_img, (2, 0, 1))[np.newaxis, ...]
    return ch_first, resized_np
