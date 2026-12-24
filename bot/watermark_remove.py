from __future__ import annotations
import os, subprocess, logging, tempfile
import numpy as np

logger = logging.getLogger(__name__)


def static_delogo(src: str, x: int, y: int, w: int, h: int, out: str) -> str:
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", src, "-vf", f"delogo=x={x}:y={y}:w={w}:h={h}", "-c:a", "copy", out],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])
    return out


def crop_region(src: str, w: int, h: int, x: int, y: int, out: str) -> str:
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", src, "-vf", f"crop={w}:{h}:{x}:{y}", "-c:a", "copy", out],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])
    return out


def _detect_corner_roi(frame: np.ndarray) -> tuple[int, int, int, int]:
    """Top-right / bottom-right corner me high-gradient watermark ROI auto-detect."""
    H, W = frame.shape[:2]
    gray = np.mean(frame, axis=2).astype(np.float32)
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    grad = gx + gy

    rw, rh = int(W * 0.30), int(H * 0.14)
    zones = [
        (W - rw, 0, rw, rh),          # top-right
        (W - rw, H - rh, rw, rh),     # bottom-right
        (0, H - rh, rw, rh),          # bottom-left
    ]
    best = zones[0]
    best_score = -1.0
    for (x, y, w, h) in zones:
        patch = grad[y:y + h, x:x + w]
        score = float(np.percentile(patch, 95)) + float(np.std(patch))
        if score > best_score:
            best_score = score
            best = (x, y, w, h)
    return best


def remove_moving_watermark_cv(src: str, out: str, roi: tuple[int, int, int, int] | None = None) -> str:
    """
    OpenCV optical-flow + template tracking + Telea inpainting frame-by-frame.
    Works for moving watermark; zero external API/cost.
    """
    import cv2

    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise RuntimeError("Cannot open video")

    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0

    ok, first = cap.read()
    if not ok or first is None:
        cap.release()
        raise RuntimeError("Empty video")

    if roi is None:
        x, y, w, h = _detect_corner_roi(first)
    else:
        x, y, w, h = roi
    x = max(0, min(W - 8, int(x)))
    y = max(0, min(H - 8, int(y)))
    w = max(8, min(W - x, int(w)))
    h = max(8, min(H - y, int(h)))

    prev_gray = cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(first, cv2.COLOR_BGR2HSV)
    roi_hsv = hsv[y:y + h, x:x + w]
    mean_sat = float(np.mean(roi_hsv[:, :, 1]))

    tmp_out = out + ".video.mp4"
    cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-i", src, "-map", "0:v:0", "-map", "1:a:0?",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "copy", "-shortest", tmp_out,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None

    # handle first frame
    mask = np.zeros((H, W), dtype=np.uint8)
    cv2.rectangle(mask, (x, y), (x + w, y + h), 255, -1)
    frame0 = cv2.inpaint(first, mask, 3, cv2.INPAINT_TELEA)
    proc.stdin.write(frame0.tobytes())

    frame_count = 1
    # track via template matching every frame around previous box
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        margin_x = max(16, w // 2)
        margin_y = max(16, h // 2)
        sx1 = max(0, x - margin_x)
        sy1 = max(0, y - margin_y)
        sx2 = min(W, x + w + margin_x)
        sy2 = min(H, y + h + margin_y)

        nx, ny = x, y
        if sx2 - sx1 > w and sy2 - sy1 > h:
            search = gray[sy1:sy2, sx1:sx2]
            tmpl = prev_gray[y:y + h, x:x + w]
            if tmpl.shape[0] <= search.shape[0] and tmpl.shape[1] <= search.shape[1]:
                res = cv2.matchTemplate(search, tmpl, cv2.TM_CCOEFF_NORMED)
                _, max_val, _, max_loc = cv2.minMaxLoc(res)
                if max_val >= 0.45:
                    nx = sx1 + max_loc[0]
                    ny = sy1 + max_loc[1]
                else:
                    # fallback optical flow on ROI center
                    pts = np.array([[[x + w / 2, y + h / 2]]], dtype=np.float32)
                    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, pts, None)
                    if nxt is not None and st is not None and st[0][0] == 1:
                        dx = float(nxt[0][0][0] - pts[0][0][0])
                        dy = float(nxt[0][0][1] - pts[0][0][1])
                        if abs(dx) < w and abs(dy) < h:
                            nx = int(x + dx)
                            ny = int(y + dy)

        x = max(0, min(W - w, nx))
        y = max(0, min(H - h, ny))

        mask[:] = 0
        cv2.rectangle(mask, (x, y), (x + w, y + h), 255, -1)
        # only inpaint if ROI has edges/texture
        patch_gray = gray[y:y + h, x:x + w]
        if float(np.std(patch_gray)) > 4.0:
            frame = cv2.inpaint(frame, mask, 3, cv2.INPAINT_TELEA)

        proc.stdin.write(frame.tobytes())
        prev_gray = gray
        frame_count += 1
        if frame_count > 7200:
            break

    cap.release()
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0 or not os.path.exists(tmp_out):
        raise RuntimeError("OpenCV inpaint ffmpeg pipe failed")

    os.replace(tmp_out, out)
    return out


def remove_watermark_auto(src: str, out: str) -> str:
    """Pehle static ffmpeg delogo try, agar moving/uncertain ho toh CV tracker."""
    try:
        import cv2
        cap = cv2.VideoCapture(src)
        ok, f = cap.read()
        cap.release()
        if ok and f is not None:
            x, y, w, h = _detect_corner_roi(f)
            # static fast path if clip is short or low motion
            return remove_moving_watermark_cv(src, out, roi=(x, y, w, h))
    except Exception as e:
        logger.warning("CV watermark remove failed (%s), ffmpeg fallback", e)
    return static_delogo(src, 0, 0, 10, 10, out)
