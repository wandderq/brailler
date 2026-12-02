import logging as lg
import shutil
from dataclasses import dataclass
from pathlib import Path

import tqdm
from PIL import Image, ImageSequence
from PIL.Image import Resampling

from brailler.const import BAYER4X4_M, DEFAULT_RESOLUTION, IMAGE_EXTS, VIDEO_EXTS, Dither

logger = lg.getLogger(__name__)

@dataclass
class Params:
    """Generator params."""

    resolution: tuple[int, int] = DEFAULT_RESOLUTION
    dither: Dither = Dither.NONE
    resampling: Resampling = Resampling.LANCZOS
    threshold: int = 128
    invert: bool = False
    debug: Path | None = None

def generate_art(filepath: Path, params: Params | None = None) -> str:
    """Generate braille art.

    Args:
        filepath (Path): image file path
        params (Params | None, optional): generator params. Defaults to None.

    Raises:
        FileNotFoundError: filepath not found
        IsADirectoryError: filepath is a dir
        ValueError: invalid filepath extension

    Returns:
        str: braille-art

    """
    logger.info("generating art params=%r", params)
    params = params or Params()
    
    _check_filepath(filepath, allowed_extensions=IMAGE_EXTS)
    
    if params.debug:
        _clear_debug_dir(params.debug)

    image = Image.open(filepath).convert("L")
    return _generate_frame(image, params)


def generate_animation(filepath: Path, params: Params | None = None) -> tuple[list[str], int | None]:
    logger.info("generating animation params=%r", params)
    params = params or Params()

    _check_filepath(filepath, allowed_extensions=VIDEO_EXTS)

    if params.debug:
        _clear_debug_dir(params.debug)
    
    if filepath.suffix == ".gif":
        return _generate_animation_gif(filepath, params)
    
    raise NotImplementedError


def _generate_animation_gif(filepath: Path, params: Params) -> tuple[list[str], int | None]:
    gif = Image.open(filepath)
    
    frame_iterator = tqdm.tqdm(
        iterable=ImageSequence.Iterator(gif),
        total=gif.n_frames,
        desc="generating frames",
        unit="f",
    )

    logger.debug("generating %d frames...")

    frames = [
        _generate_frame(frame_image.convert("L"), params, i=i)
        for i, frame_image in enumerate(frame_iterator)
    ]
    avg_fps = _gif_avg_fps(gif)

    return frames, avg_fps


def _gif_avg_fps(gif: Image.Image) -> int | None:
    gif.seek(0)
    frames = duration = 0
    while True:
        try:
            frames += 1
            duration += gif.info["duration"]
            gif.seek(gif.tell() + 1)
        except EOFError:
            return frames / duration * 1000
    return None


def _check_filepath(filepath: Path, allowed_extensions: list[str]) -> None:
    logger.debug("checking filepath: %s", filepath)
    if not filepath.exists():
        raise FileNotFoundError(filepath)
    
    if filepath.is_dir():
        raise IsADirectoryError(filepath)

    if filepath.suffix not in allowed_extensions:
        err_msg = f"invalid file extension: {filepath.suffix}"\
            if filepath.suffix else "file extension missing"
        raise ValueError(err_msg)


def _clear_debug_dir(debug: Path) -> None:
    for item in debug.iterdir():
        if item.name == "brailler.log":
            continue

        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item)
        else:
            item.unlink()


def _generate_frame(image: Image.Image, params: Params, *, i: int | None = None) -> str:
    if params.debug:
        name = f"frame{i}_source.jpg" if i else "source.jpg"
        image.save(params.debug / name)

    image = _resize_image(image, params.resolution, params.resampling)
    if params.debug:
        name = f"frame{i}_resized.jpg" if i else "resized.jpg"
        image.save(params.debug / name)

    image = _binarize_image(image, params.dither, params.threshold)
    if params.debug:
        name = f"frame{i}_binarized.jpg" if i else "binarized.jpg"
        image.save(params.debug / name)

    image = _invert_image(image) if params.invert else image
    return _image_to_braille(image)


def _resize_image(image: Image.Image, resolution: tuple[int, int], resampling: Resampling) -> Image.Image:
    return image.resize(size=(resolution[0] * 2, resolution[1] * 4), resample=resampling)


def _binarize_image(image: Image.Image, dither: Dither, threshold: int) -> None:
    if dither == Dither.FLOYDSTEINBERG:
        return _binarize_floyd_steinberg(image, threshold)
    
    if dither == Dither.ATKINSON:
        return _binarize_atkinson(image, threshold)
    
    if dither == Dither.BAYER4X4:
        return _binarize_bayer4x4(image)
    
    return _binarize_bare(image, threshold)


def _clamp(val: float) -> int:
    return max(0, min(255, round(val)))


def _binarize_floyd_steinberg(image: Image.Image, threshold: int) -> Image.Image:
    w, h = image.size
    buffer = list(image.tobytes())

    for y in range(h):
        for x in range(w):
            i = (y * w) + x

            old = buffer[i]
            new = 255 if old > threshold else 0
            buffer[i] = new

            # 1/16 of error
            err = (old - new) / 16.0

            if x + 1 < w:
                # (x+1, y): 7/16
                buffer[i + 1] = _clamp(buffer[i + 1] + err * 7)
            
            if y + 1 < h:
                # (x, y+1): 5/16
                buffer[i + w] = _clamp(buffer[i + w] + err * 5)

                if x - 1 >= 0:
                    # (x-1, y+1): 3/16
                    buffer[i + w - 1] = _clamp(buffer[i + w - 1] + err * 3)
                
                if x + 1 < w:
                    # (x+1, y+1): 1/16
                    buffer[i + w + 1] = _clamp(buffer[i + w + 1] + err)
    
    return Image.frombytes("L", (w, h), bytearray(buffer)).convert("1")


def _binarize_atkinson(image: Image.Image, threshold: int) -> Image.Image:
    w, h = image.size
    buffer = list(image.tobytes())

    for y in range(h):
        for x in range(w):
            i = (y * w) + x

            old = buffer[i]
            new = 255 if old > threshold else 0
            buffer[i] = new

            # 1/8 of error
            err = (old - new) / 8.0

            if x + 1 < w:
                # (x+1, y): 1/8
                buffer[i + 1] = _clamp(buffer[i + 1] + err)

            if x + 2 < w:
                # (x+2, y): 1/8
                buffer[i + 2] = _clamp(buffer[i + 2] + err)
            
            if y + 1 < h:
                # (x, y+1): 1/8
                buffer[i + w] = _clamp(buffer[i + w] + err)

                if x - 1 >= 0:
                    # (x-1, y+1): 1/8
                    buffer[i + w - 1] = _clamp(buffer[i + w - 1] + err)
                
                if x + 1 < w:
                    # (x+1, y+1): 1/8
                    buffer[i + w + 1] = _clamp(buffer[i + w + 1] + err)
            
            if y + 2 < h:
                # (x, y+2): 1/8
                buffer[i + w * 2] = _clamp(buffer[i + w * 2] + err)
    
    return Image.frombytes("L", (w, h), bytearray(buffer)).convert("1")


def _binarize_bayer4x4(image: Image.Image) -> Image.Image:
    w, h = image.size
    buffer = list(image.tobytes())

    for y in range(h):
        for x in range(w):
            threshold = BAYER4X4_M[y % 4][x % 4] / 16
            pixel_i = (y * w) + x

            if buffer[pixel_i] / 255 > threshold:
                buffer[pixel_i] = 255
            else:
                buffer[pixel_i] = 0
    
    return Image.frombytes("L", (w, h), bytes(buffer)).convert("1")


def _binarize_bare(image: Image.Image, threshold: int) -> Image.Image:
    return image.point(lambda p: 255 if p > threshold else 0, mode="1")


def _invert_image(image: Image.Image) -> Image.Image:
    return image.point(lambda p: 255 - p)


def _image_to_braille(image: Image.Image) -> str:
    w, h = image.size
    
    # split image in 2x4 blocks
    blocks = [
        [
            tuple(image.crop((x, y, x+2, y+4)).getdata())
            for x in range(0, w, 2)
        ]
        for y in range(0, h, 4)
    ]

    return "\n".join(
        "".join(_block_to_braille(block) for block in row)
        for row in blocks
    )


def _block_to_braille(block: tuple[int, ...]) -> str:
    bits = 0x2800

    if block[0]:
        bits |= 0b00000001
    if block[2]:
        bits |= 0b00000010
    if block[4]:
        bits |= 0b00000100
    if block[1]:
        bits |= 0b00001000
    if block[3]:
        bits |= 0b00010000
    if block[5]:
        bits |= 0b00100000
    if block[6]:
        bits |= 0b01000000
    if block[7]:
        bits |= 0b10000000
    
    return chr(bits)

