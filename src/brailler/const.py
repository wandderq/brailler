from enum import IntEnum

DEFAULT_RESOLUTION = (40, 18)
DEFAULT_THRESHOLD = 210

IMAGE_FORMATS = [".png", ".jpg", ".jpeg"]
VIDEO_FORMATS = [".mp4"]

BAYER4X4_M = (
    ( 0,  8,  2, 10),
    (12,  4, 14,  6),
    ( 3, 11,  1,  9),
    (15,  7, 13,  5),
)

class Dither(IntEnum):
    """Dithering algorithm."""
    
    FLOYDSTEINBERG = 1
    ATKINSON = 2
    BAYER4X4 = 3
    NONE = 4
