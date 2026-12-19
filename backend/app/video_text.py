"""Words on a finished video, typeset by AIMVA instead of painted by the video model.

Owner, 2026-12-18 (on a test Reel): "the text, the title nothing looks good except for the video". Video models letter
badly (thin gold type over a saree, odd bands, a blank white panel). So the model now makes clean footage only
(app/house_rules.py) and the headline, offer and button are set here with the same designer the pictures use
(app/text_layers.py: real fonts, the calm side of the frame, a soft scrim, brand colours, Indian scripts), then laid
over the clip with ffmpeg (imageio-ffmpeg ships its own binary, owner approved 2026-12-18). The words fade in after
the opening second so the hook stays clean. Any failure keeps the plain clip: the video still counts.
"""
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image

log = logging.getLogger(__name__)
TIMEOUT = 180


def _ffmpeg() -> Optional[str]:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 - not installed: videos stay as they came
        log.warning("imageio-ffmpeg is missing: video words are skipped")
        return None


def _run(args: List[str]) -> None:
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=TIMEOUT)


def typeset(video: bytes, words: str, button: str = "", colors: Optional[list] = None, context: str = "",
            start: float = 1.0) -> Optional[Tuple[bytes, list]]:
    """(new mp4 bytes, layers) with the words over the clip, or None when there is nothing to set or it fails."""
    if not (words or button):
        return None
    exe = _ffmpeg()
    if not exe:
        return None
    from . import text_layers as TL
    try:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            src, frame, over, out = d / "in.mp4", d / "frame.png", d / "words.png", d / "out.mp4"
            src.write_bytes(video)
            _run([exe, "-y", "-loglevel", "error", "-ss", "2", "-i", str(src), "-frames:v", "1", str(frame)])
            if not frame.exists():  # very short clip: take the first frame
                _run([exe, "-y", "-loglevel", "error", "-i", str(src), "-frames:v", "1", str(frame)])
            img = Image.open(frame).convert("RGB")
            layers = TL.design(img, words, button or None, colors, context)
            if not layers:
                return None
            TL.render(img, layers, overlay=True).save(over)
            fade = (f"[1:v]format=rgba,fade=t=in:st={start}:d=0.5:alpha=1[w];"
                    "[0:v][w]overlay=0:0:shortest=1:format=auto,format=yuv420p[v]")
            _run([exe, "-y", "-loglevel", "error", "-i", str(src), "-loop", "1", "-i", str(over),
                  "-filter_complex", fade, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast",
                  "-crf", "20", "-c:a", "copy", "-movflags", "+faststart", str(out)])
            return out.read_bytes(), layers
    except Exception:  # noqa: BLE001 - keep the plain clip
        log.warning("typesetting words on a video failed", exc_info=True)
        return None
