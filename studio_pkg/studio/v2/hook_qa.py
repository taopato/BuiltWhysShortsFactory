"""Check action-zone visibility and motion on the actual rendered opening."""
import numpy as np
from PIL import Image


def check_hook(stills):
    issues = []
    images = []
    for stamp in ("000.00", "000.60", "001.20", "002.10"):
        with Image.open(stills / f"t{stamp}.jpg") as img:
            # Ignore header and captions: lettering alone is not a moving mechanism.
            gray = img.convert("L").resize((108, 192), Image.Resampling.BILINEAR)
            images.append(np.asarray(gray, dtype=np.float32)[48:121, 7:101])
    first = images[0]
    visible = float(np.mean(first > np.median(first) + 32))
    motion = max(float(np.abs(img - first).mean()) for img in images[1:3])
    if visible < .012:
        issues.append("opening subject has too little contrast in the action zone")
    if motion < .45:
        issues.append("opening subject does not move within 1.2 seconds")
    return {"pass": not issues, "issues": issues, "visible_fraction": round(visible, 4),
            "motion": round(motion, 3), "sample_seconds": [0, .6, 1.2, 2.1]}
