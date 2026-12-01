import re
from enum import IntEnum


class Dither(IntEnum):
    """Dithering algorithm."""
    
    FLOYDSTEINBERG = 1
    ATKINSON = 2
    BAYER4X4 = 3
    NONE = 4

DEFAULT_RESOLUTION = (40, 18)
DEFAULT_THRESHOLD = 210

IMAGE_EXTS = [".png", ".jpg", ".jpeg"]
VIDEO_EXTS = [".gif", ".mp4"]

BAYER4X4_M = (
    ( 0,  8,  2, 10),
    (12,  4, 14,  6),
    ( 3, 11,  1,  9),
    (15,  7, 13,  5),
)

RESOLUTION_RE = re.compile(r"([0-9]+)x([0-9]+)")

