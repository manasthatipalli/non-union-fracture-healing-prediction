from io import BytesIO

import cv2
import numpy as np
from PIL import Image


MAX_BYTES = 4 * 1024 * 1024
MAX_PIXELS = 12_000_000
INVALID = "Invalid image. Please upload a clear, grayscale bone X-ray. Photos, IDs and screenshots are not supported."


class InvalidXray(ValueError):
    pass


def screen_upload(upload):
    if not upload or not upload.size:
        raise InvalidXray("Please select a bone X-ray image.")
    if upload.size > MAX_BYTES:
        raise InvalidXray("Please select a JPEG or PNG image no larger than 4 MB.")

    data = upload.read(MAX_BYTES + 1)
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as source:
            width, height = source.size
            if min(width, height) < 128 or width * height > MAX_PIXELS:
                raise InvalidXray("Use an X-ray at least 128 pixels on each side and at most 12 megapixels.")
            if getattr(source, "is_animated", False) or source.mode == "CMYK":
                raise InvalidXray(INVALID)
            source.verify()
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    except InvalidXray:
        raise
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError, cv2.error) as exc:
        raise InvalidXray("Invalid image. Upload a bone X-ray in JPEG or PNG format.") from exc

    if image is None:
        raise InvalidXray(INVALID)
    if image.dtype == np.uint16:
        image = cv2.convertScaleAbs(image, alpha=1 / 257)
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.shape[2] == 4:
        if np.any(image[:, :, 3] != 255):
            raise InvalidXray(INVALID)
        image = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)

    sample = cv2.resize(image, (256, 256), interpolation=cv2.INTER_AREA)
    chroma = np.ptp(sample, axis=2)
    if np.mean(chroma > 16) > 0.015 or np.mean(chroma) > 6:
        raise InvalidXray(INVALID)

    gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
    low, high = np.percentile(gray, (2, 98))
    if high - low < 55 or np.mean((gray > 30) & (gray < 230)) < 0.12:
        raise InvalidXray(INVALID)
    if np.mean(gray < 65) < 0.04 or np.mean(gray[48:208, 48:208] > 240) > 0.35:
        raise InvalidXray(INVALID)

    edges = cv2.Canny(gray, 60, 130)
    if not 0.001 < np.mean(edges > 0) < 0.115:
        raise InvalidXray(INVALID)
    if np.mean(cv2.absdiff(gray, cv2.GaussianBlur(gray, (5, 5), 1))) > 10:
        raise InvalidXray(INVALID)
    return image
