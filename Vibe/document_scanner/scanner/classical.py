"""Stack 1: Classical fast & sharp document enhancement."""

from __future__ import annotations

import cv2
import numpy as np

VALID_MODES = {"raw", "magic", "grayscale", "bw"}


def _estimate_broad_illumination(img: np.ndarray) -> np.ndarray:
    """Estimate wide uneven lighting / lamp gradient / corner vignette without border lag."""
    h, w = img.shape[:2]
    max_dim = max(h, w)
    scale = min(1.0, 512.0 / float(max_dim))
    if scale < 1.0:
        small_w = max(1, int(round(w * scale)))
        small_h = max(1, int(round(h * scale)))
        small = cv2.resize(img, (small_w, small_h), interpolation=cv2.INTER_AREA)
    else:
        small = img
        small_h, small_w = h, w

    sm = max(small_h, small_w)
    k = max(15, int(round(sm * 0.045)) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    closed = cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel)
    mk = max(21, min(61, int(round(sm * 0.065)) | 1))
    bg_small = cv2.medianBlur(closed, mk)
    gk = max(7, int(round(sm * 0.025)) | 1)
    bg_small = cv2.GaussianBlur(bg_small, (gk, gk), 0)

    if scale < 1.0:
        return cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)
    return bg_small


def _estimate_shadow_map(img: np.ndarray) -> np.ndarray:
    """Estimate local cast-shadow illumination map while preserving exact sharp shadow edges."""
    h, w = img.shape[:2]
    max_dim = max(h, w)
    scale = min(1.0, 800.0 / float(max_dim))
    if scale < 1.0:
        small_w = max(1, int(round(w * scale)))
        small_h = max(1, int(round(h * scale)))
        small = cv2.resize(img, (small_w, small_h), interpolation=cv2.INTER_AREA)
    else:
        small = img
        small_h, small_w = h, w

    sm = max(small_h, small_w)
    # MORPH_CLOSE (dilate + erode) bridges ink strokes without shifting sharp shadow boundaries
    dk = max(7, int(round(sm * 0.014)) | 1)
    closed = cv2.morphologyEx(
        small,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dk, dk)),
    )
    mk = max(15, min(35, int(round(sm * 0.028)) | 1))
    bg_small = cv2.medianBlur(closed, mk)
    # Edge-preserving bilateral smoothing removes grain without haloing across shadow edges
    bg_small = cv2.bilateralFilter(bg_small, d=7, sigmaColor=25, sigmaSpace=7)

    if scale < 1.0:
        return cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)
    return bg_small


def remove_uneven_lighting(
    img: np.ndarray,
    *,
    light_balance: float = 0.90,
    shadow_strength: float = 0.85,
) -> tuple[np.ndarray, list[str]]:
    """Flatten uneven lighting and remove localized cast shadows.

    Operates per-channel (BGR or grayscale) using Retinex / von Kries division so both
    luminance gradients and color-temperature casts (warm lamp vs. cool blue shadow)
    are neutralized accurately without distorting ink hues or contrast.

    Runs edge-preserving local shadow estimation before broad illumination flattening
    so sharp cast-shadow boundaries are never smeared into halos.
    """
    lb = float(np.clip(light_balance, 0.0, 1.0))
    ss = float(np.clip(shadow_strength, 0.0, 1.0))
    if lb <= 0.0 and ss <= 0.0:
        return img, []

    steps: list[str] = []
    out_f = img.astype(np.float32)

    if ss > 0.0:
        u8 = np.clip(out_f, 0.0, 255.0).astype(np.uint8)
        bg_shadow = _estimate_shadow_map(u8).astype(np.float32)
        gain = np.minimum(252.0 / np.maximum(bg_shadow, 20.0), 6.5)
        norm = np.clip(out_f * gain, 0.0, 255.0)
        out_f = (1.0 - ss) * out_f + ss * norm
        steps.append("shadow-removal")

    if lb > 0.0:
        u8 = np.clip(out_f, 0.0, 255.0).astype(np.uint8)
        bg_broad = _estimate_broad_illumination(u8).astype(np.float32)
        gain = np.minimum(252.0 / np.maximum(bg_broad, 20.0), 6.5)
        norm = np.clip(out_f * gain, 0.0, 255.0)
        out_f = (1.0 - lb) * out_f + lb * norm
        steps.append("uneven-light")

    return np.clip(out_f, 0.0, 255.0).astype(np.uint8), steps


def _stretch_contrast(img: np.ndarray, contrast: float) -> np.ndarray:
    """Push top ~2% paper highlights toward 255 while preserving dark ink."""
    c = float(np.clip(contrast, 0.5, 2.5))
    if abs(c - 1.0) < 1e-3:
        return img

    if img.ndim == 2:
        low_val = float(np.percentile(img, 0.5))
        high_val = float(np.percentile(img, 98.0))
        if high_val <= low_val + 1.0:
            return img
        stretched = (img.astype(np.float32) - low_val) * (255.0 / (high_val - low_val))
        # Apply gentle contrast pivot around mid-tones
        centered = (stretched - 127.5) * c + 127.5
        return np.clip(centered, 0.0, 255.0).astype(np.uint8)

    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    low_val = float(np.percentile(l_ch, 0.5))
    high_val = float(np.percentile(l_ch, 98.0))
    if high_val > low_val + 1.0:
        stretched = (l_ch.astype(np.float32) - low_val) * (255.0 / (high_val - low_val))
        centered = (stretched - 127.5) * c + 127.5
        l_ch = np.clip(centered, 0.0, 255.0).astype(np.uint8)
    merged = cv2.merge([l_ch, a_ch, b_ch])
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def _unsharp_mask(img: np.ndarray, sharpen: float) -> np.ndarray:
    """Apply subtle unsharp mask scaled by sharpen."""
    s = float(np.clip(sharpen, 0.0, 2.0))
    if s <= 0.0:
        return img
    blurred = cv2.GaussianBlur(img, (0, 0), sigmaX=1.2)
    amount = 0.8 * s
    return cv2.addWeighted(img, 1.0 + amount, blurred, -amount, 0)


def _sauvola_threshold(gray: np.ndarray, window_size: int, k: float = 0.2) -> np.ndarray:
    """Vectorized integral-image Sauvola adaptive thresholding."""
    w = max(3, int(window_size) | 1)
    r = w // 2
    padded = cv2.copyMakeBorder(gray, r, r, r, r, borderType=cv2.BORDER_REFLECT_101).astype(np.float64)

    integ = cv2.integral(padded)
    integ_sq = cv2.integral(padded * padded)

    area = float(w * w)
    win_sum = integ[w:, w:] - integ[:-w, w:] - integ[w:, :-w] + integ[:-w, :-w]
    win_sum_sq = integ_sq[w:, w:] - integ_sq[:-w, w:] - integ_sq[w:, :-w] + integ_sq[:-w, :-w]

    mean = win_sum / area
    var = np.maximum(win_sum_sq / area - mean * mean, 0.0)
    std = np.sqrt(var)

    thresh = mean * (1.0 + float(k) * (std / 128.0 - 1.0))
    return np.where(gray.astype(np.float64) > thresh, 255, 0).astype(np.uint8)


def process_classical(
    img_bgr: np.ndarray,
    *,
    mode: str = "magic",
    light_balance: float = 0.90,
    shadow_strength: float = 0.85,
    contrast: float = 1.15,
    sharpen: float = 0.6,
) -> tuple[np.ndarray, list[str]]:
    """Process a document image with classical computer vision filters.

    Modes:
      - "raw": unchanged
      - "magic": uneven-light & shadow removal + contrast stretch + unsharp mask
      - "grayscale": uneven-light & shadow-removed grayscale (3-channel BGR) + contrast + sharpen
      - "bw": uneven-light & shadow removal + integral-image Sauvola B&W
    """
    if mode not in VALID_MODES:
        raise ValueError(f"Invalid classical mode {mode!r}; expected one of {sorted(VALID_MODES)}")

    if mode == "raw":
        return img_bgr, ["raw"]

    steps: list[str] = []

    if mode == "magic":
        out, light_steps = remove_uneven_lighting(
            img_bgr,
            light_balance=light_balance,
            shadow_strength=shadow_strength,
        )
        steps.extend(light_steps)
        out = _stretch_contrast(out, contrast)
        if abs(contrast - 1.0) >= 1e-3:
            steps.append("contrast-stretch")
        out = _unsharp_mask(out, sharpen)
        if sharpen > 0:
            steps.append("unsharp-mask")
        return out, steps

    if mode == "grayscale":
        out, light_steps = remove_uneven_lighting(
            img_bgr,
            light_balance=light_balance,
            shadow_strength=shadow_strength,
        )
        steps.extend(light_steps)
        gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        steps.append("grayscale")
        gray = _stretch_contrast(gray, contrast)
        if abs(contrast - 1.0) >= 1e-3:
            steps.append("contrast-stretch")
        gray = _unsharp_mask(gray, sharpen)
        if sharpen > 0:
            steps.append("unsharp-mask")
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), steps

    # mode == "bw"
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gray, light_steps = remove_uneven_lighting(
        gray,
        light_balance=light_balance,
        shadow_strength=shadow_strength,
    )
    steps.extend(light_steps)

    h, w = gray.shape[:2]
    win_size = min(75, max(15, int(round(min(h, w) * 0.025)) | 1))
    k_val = float(np.clip(0.2 + (1.15 - float(contrast)) * 0.12, 0.08, 0.45))
    bw = _sauvola_threshold(gray, window_size=win_size, k=k_val)
    steps.append("sauvola-bw")
    return cv2.cvtColor(bw, cv2.COLOR_GRAY2BGR), steps
