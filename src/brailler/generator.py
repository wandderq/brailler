import logging as lg
from pathlib import Path

from PIL import Image, ImageSequence
from PIL.Image import Resampling
from tqdm import tqdm

from brailler.const import BAYER4X4_M, IMAGE_FORMATS, VIDEO_FORMATS, Dither

logger = lg.getLogger(__name__)


class BrailleArtGenerator:
    """Braille-art generator."""

    def __init__(self, filepath: str | Path, *, debug: bool = False) -> None:
        """Initialize Braille-art generator.

        Args:
            filepath (str | Path): image filepath
            debug (bool, optional): enable debug features. Defaults to False.

        """
        self.debug = Path.cwd() / "debug" if debug else None
        self.filepath = Path(filepath)
        
        if self.filepath.suffix in IMAGE_FORMATS:
            self.type = "image"
            self.image = self._load_image(self.filepath, gif=False)
        
        elif self.filepath.suffix in VIDEO_FORMATS:
            self.type = "video"
        
        elif self.filepath.suffix == ".gif":
            self.type = "gif"
            self.image = self._load_image(self.filepath, gif=True)
        
        else:
            err_msg = f"unsupported filetype: {filepath.suffix or filepath.name}"
            raise ValueError(err_msg)
        
    
    def generate(self, *,
            resolution: tuple[int, int],
            fps: int,
            dither: Dither,
            resampling: Resampling,
            threshold: int,
            invert: bool,
        ) -> str | list[str]:
        """Generate braille-art.

        Args:
            resolution (tuple[int, int]): target resolution in characters
            dither (Dither): dithering algorithm
            resampling (Resampling): resampling algorithm
            threshold (int): binnarization threshold
            invert (bool): whether invert colors or not

        Raises:
            NotImplemented: video  # !WIP

        Returns:
            str | list[str]: single frame (for image) | multiple frames (video/gif)

        """
        if self.type == "image":
            return self._generate_frame(
                image=self.image,
                resolution=resolution,
                dither=dither,
                resampling=resampling,
                threshold=threshold,
                invert=invert,
            )
        
        if self.type == "gif":
            return self._generate_gif(
                image=self.image,
                resolution=resolution,
                fps=fps,
                dither=dither,
                resampling=resampling,
                threshold=threshold,
                invert=invert,
            )
        
        # video
        raise NotImplementedError
        
    
    def _generate_gif(self, *,
            image: Image.Image,
            resolution: tuple[int, int],
            fps: int,
            dither: Dither,
            resampling: Resampling,
            threshold: int,
            invert: bool,
        ) -> list[str]:
        frames = list(self._iter_gif(image, fps))
        iterator = tqdm(
            iterable=frames,
            total=len(frames),
            desc="generating gif",
            unit="frame",
        )
        return [
            self._generate_frame(
                image=frame,
                resolution=resolution,
                dither=dither,
                resampling=resampling,
                threshold=threshold,
                invert=invert,
            )
            for frame in iterator
        ]



    def _iter_gif(self, gif: Image.Image, fps: int) -> Image.Image:
        target_step_ms = 1000.0 / fps
        fallback_duration_ms = 1000.0 / 24.0
        
        current_time_ms = 0.0
        next_capture_time_ms = 0.0

        logger.debug("target_step_ms=%d, fallback_duration_ms=%d", target_step_ms, fallback_duration_ms)
        for i, frame in enumerate(ImageSequence.Iterator(gif)):
            duration_ms = frame.info.get("duration", fallback_duration_ms)
            if duration_ms <= 0:
                duration_ms = fallback_duration_ms
            
            while next_capture_time_ms < current_time_ms + duration_ms:
                logger.debug("iterating gif: frame=%d, duration=%d, current_time=%d, next_capture_time=%d", i, duration_ms, current_time_ms, next_capture_time_ms)
                yield frame.convert("L")
                next_capture_time_ms += target_step_ms
            
            current_time_ms += duration_ms



    def _generate_frame(self, *,
            image: Image.Image,
            resolution: tuple[int, int],
            dither: Dither,
            resampling: Resampling,
            threshold: int,
            invert: bool,
        ) -> str:
        """Generate Braille-art frame.

        Args:
            image (Image.Image): input image
            resolution (tuple[int, int]): target resolution in characters
            dither (Dither): dithering algorithm
            resampling (Resampling): resampling algorithm
            threshold (int): binnarization threshold
            invert (bool): whether invert colors or not

        Returns:
            str: Braille-art

        """
        logger.debug(
            (
                "generating art\n"
                "  image: %r\n"
                "  resolution (char): %s\n"
                "  dither: %s\n"
                "  resampling: %s\n"
                "  threshold: %s\n"
                "  invert: %s\n"
            ),
            image, resolution, dither.name, resampling.name, threshold, invert,
        )

        image = self._resize_image(image, resolution, resampling)
        image = self._binarize_image(image, dither, threshold)
        
        if invert:
            image = self._invert_image(image)

        return self._image_to_braille(image)
    
    def _load_image(self, filepath: str | Path, *, gif: bool = True) -> Image.Image:
        image = Image.open(filepath)
        if not gif:
            image = image.convert("L")

        if self.debug:
            loaded_name = f"loaded{self.filepath.suffix}"
            logger.debug("saving %s", loaded_name)
            image.save(self.debug / loaded_name)
        
        return image


    def _resize_image(self, image: Image.Image, resolution: tuple[int, int], resampling: Resampling) -> Image.Image:
        resolution_px = resolution[0] * 2, resolution[1] * 4

        logger.info("resizing image to %dx%d", *resolution_px)
        resized = image.resize(resolution_px, resample=resampling)

        if self.debug is not None:
            logger.debug("saving resized.jpg")
            resized.save(self.debug / "resized.jpg")
        
        return resized

    
    def _binarize_image(self, image: Image.Image, dither: Dither, threshold: int) -> None:
        logger.info("binarizing image")
        if dither == Dither.BAYER4X4:
            binarized = self._binarize_bayer4x4(image)
        
        elif dither == Dither.FLOYDSTEINBERG:
            binarized = self._binarize_floyd_steinberg(image, threshold)
        
        elif dither == Dither.ATKINSON:
            binarized = self._binarize_atkinson(image, threshold)
        
        elif dither == Dither.NONE:
            binarized = self._binarize_bare(image, threshold)
        
        else:
            err_msg = f"unsupported dither algorithm: {dither.name}"
            raise ValueError(err_msg)
        
        if self.debug:
            logger.debug("saving binarized.jpg")
            binarized.save(self.debug / "binarized.jpg")
        
        return binarized
    
    def _clamp(self, val: float) -> int:
        return max(0, min(255, round(val)))

    def _binarize_floyd_steinberg(self, image: Image.Image, threshold: int) -> Image.Image:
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
                    buffer[i + 1] = self._clamp(buffer[i + 1] + err * 7)
                
                if y + 1 < h:
                    # (x, y+1): 5/16
                    buffer[i + w] = self._clamp(buffer[i + w] + err * 5)

                    if x - 1 >= 0:
                        # (x-1, y+1): 3/16
                        buffer[i + w - 1] = self._clamp(buffer[i + w - 1] + err * 3)
                    
                    if x + 1 < w:
                        # (x+1, y+1): 1/16
                        buffer[i + w + 1] = self._clamp(buffer[i + w + 1] + err)
        
        return Image.frombytes("L", (w, h), bytearray(buffer)).convert("1")


    def _binarize_atkinson(self, image: Image.Image, threshold: int) -> Image.Image:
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
                    buffer[i + 1] = self._clamp(buffer[i + 1] + err)

                if x + 2 < w:
                    # (x+2, y): 1/8
                    buffer[i + 2] = self._clamp(buffer[i + 2] + err)
                
                if y + 1 < h:
                    # (x, y+1): 1/8
                    buffer[i + w] = self._clamp(buffer[i + w] + err)

                    if x - 1 >= 0:
                        # (x-1, y+1): 1/8
                        buffer[i + w - 1] = self._clamp(buffer[i + w - 1] + err)
                    
                    if x + 1 < w:
                        # (x+1, y+1): 1/8
                        buffer[i + w + 1] = self._clamp(buffer[i + w + 1] + err)
                
                if y + 2 < h:
                    # (x, y+2): 1/8
                    buffer[i + w * 2] = self._clamp(buffer[i + w * 2] + err)
        
        return Image.frombytes("L", (w, h), bytearray(buffer)).convert("1")

    
    def _binarize_bayer4x4(self, image: Image.Image) -> Image.Image:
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
    

    def _binarize_bare(self, image: Image.Image, threshold: int) -> Image.Image:
        return image.point(
            lambda p: 255 if p > threshold else 0,
            mode="L",
        )
    

    def _invert_image(self, image: Image.Image) -> Image.Image:
        logger.info("inverting image colors")
        return image.point(lambda p: 255 if p == 0 else 0)

    
    def _block_to_braille(self, block: tuple[int, ...]) -> str:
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

    
    def _image_to_braille(self, image: Image.Image) -> str:
        logger.info("converting image into braille symbols")
        w, h = image.size
        blocks = [
            [
                tuple(image.crop((x, y, x+2, y+4)).getdata())
                for x in range(0, w, 2)
            ]
            for y in range(0, h, 4)
        ]

        b_w, b_h = w // 2, h // 4

        art = ""

        for y in range(b_h):
            for x in range(b_w):
                art += self._block_to_braille(blocks[y][x])
            
            if y != b_h - 1:
                art += "\n"
        
        if self.debug:
            logger.debug("saving art.txt")
            with (self.debug / "art.txt").open("w") as file:
                file.write(art)

        return art
