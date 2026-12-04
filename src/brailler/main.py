import logging as lg
import sys
import time
from argparse import ArgumentParser, ArgumentTypeError
from pathlib import Path

from colorlog import ColoredFormatter
from PIL.Image import Resampling

from brailler import __version__
from brailler.const import DEFAULT_RESOLUTION, DEFAULT_THRESHOLD, IMAGE_EXTS, RESOLUTION_RE, VIDEO_EXTS, Dither
from brailler.generator import Params, _check_filepath, generate_animation, generate_art

logger = lg.getLogger(__name__)

def _build_argparser() -> ArgumentParser:
    argparser = ArgumentParser(
        description="braille-based text art generator",
        epilog="source: https://github.com/wandderq/brailler",
    )

    argparser.add_argument(
        "input",
        type=Path,
        help="input image/video/gif path",
    )

    argparser.add_argument(
        "-r", "--resolution",
        type=_resolution,
        default=DEFAULT_RESOLUTION,
        help=(
            "output resolution in characters "
            "(format: WIDTHxHEIGHT) "
            f"(default: {DEFAULT_RESOLUTION[0]}x{DEFAULT_RESOLUTION[1]})"
        ),
    )

    argparser.add_argument(
        "-f", "--fps",
        type=_fps,
        default=None,
        help="animation FPS (video/gif only) (default: original)",
    )

    argparser.add_argument(
        "-t", "--threshold",
        type=_threshold,
        default=DEFAULT_THRESHOLD,
        help=f"binarization threshold (0-255) (default: {DEFAULT_THRESHOLD})",
    )

    argparser.add_argument(
        "-R", "--resampling",
        type=_resampling,
        default=Resampling.LANCZOS,
        help=(
            "resampling algorithm "
            "(default: lanczos) "
            f"(available: {','.join(r.name.lower() for r in Resampling)})"
        ),
    )

    argparser.add_argument(
        "-d", "--dither",
        type=_dither,
        default=Dither.NONE,
        help=(
            "dithering algorithm "
            "(default: none) "
            f"(available: {','.join(d.name.lower() for d in Dither)})"
        ),
    )
    
    argparser.add_argument(
        "-i", "--invert",
        action="store_true",
        help="invert colors",
    )

    argparser.add_argument(
        "-o", "--output",
        type=Path,
        default=None,
        help="output path (default: None)",
    )

    argparser.add_argument(
        "--loop",
        action="store_true",
        help="play in infinite loop (video/gif only)",
    )

    argparser.add_argument(
        "-V", "--version",
        action="version",
        version=__version__,
    )

    argparser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="verbose mode (INFO logs)",
    )

    argparser.add_argument(
        "--debug",
        type=Path,
        default=None,
        help="debug dir (default: None) (also activates DEBUG logs)",
    )
    
    return argparser

def _resampling(name: str) -> Resampling:
    try:
        return Resampling[name.upper()]
    
    except KeyError:
        raise ArgumentTypeError(name) from None

def _dither(name: str) -> Dither:
    try:
        return Dither[name.upper()]

    except KeyError:
        raise ArgumentTypeError(name) from None

def _resolution(string: str) -> tuple[int, int]:
    match = RESOLUTION_RE.match(string.lower().strip())

    if match:
        resolution = (
            int(match.group(1)),
            int(match.group(2)),
        )

        if resolution[0] <= 0 or resolution[1] <= 0:
            raise ArgumentTypeError(resolution)
        
        return resolution

    raise ArgumentTypeError(resolution)

def _threshold(string: str) -> int:
    if not string.isdigit():
        raise ArgumentTypeError(string)
    
    threshold = int(string)

    if threshold < 0 or threshold > 255:  # noqa: PLR2004
        raise ArgumentTypeError(string)
    
    return threshold

def _fps(string: str) -> int:
    if not string.isdigit():
        raise ArgumentTypeError(string)
    
    fps = int(string)

    if fps < 1:
        raise ArgumentTypeError(string)
    
    return fps

def _setup_logger(*, debug: Path | None, verbose: bool) -> None:
    logger = lg.getLogger("brailler")
    logger.handlers.clear()
    logger.setLevel(lg.DEBUG if debug else lg.INFO if verbose else lg.WARNING)

    stream_handler = lg.StreamHandler(stream=sys.stdout)
    stream_handler.setFormatter(ColoredFormatter(
        log_colors={
            "DEBUG": "blue",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
        },
        fmt="{name}: {log_color}{message}{reset}",
        style="{",
    ))

    logger.addHandler(stream_handler)

    if debug:
        file_handler = lg.FileHandler(debug / "brailler.log", mode="w")
        file_handler.setFormatter(lg.Formatter(
            fmt="{asctime} {name} {levelname}: {message}",
            datefmt="%Y.%m.%d %H:%M:%S",
            style="{",
        ))
        logger.addHandler(file_handler)


def main() -> None:
    """Run brailler CLI."""
    argparser = _build_argparser()
    args = argparser.parse_args()
    
    _setup_logger(debug=args.debug, verbose=args.verbose)

    _check_filepath(args.input, allowed_extensions=IMAGE_EXTS + VIDEO_EXTS)

    params = Params(
        resolution=args.resolution,
        dither=args.dither,
        resampling=args.resampling,
        threshold=args.threshold,
        invert=args.invert,
        debug=args.debug,
    )

    if args.input.suffix in IMAGE_EXTS:
        _process_art(args.input, params, args.output)
    else:
        _process_animation(args.input, params, args.output, fps=args.fps, loop=args.loop)
        

def _process_art(filepath: Path, params: Params, output: Path) -> None:
    art = generate_art(filepath, params)

    if output:
        with output.open(mode="w") as file:
            file.write(art + "\n")

    sys.stdout.write(art + "\n")
    sys.stdout.flush()


def _process_animation(filepath: Path, params: Params, output: Path, *, fps: int, loop: bool) -> None:
    art, avg_fps = generate_animation(filepath, params)

    if output:
        with output.open(mode="w") as file:
            file.write("\n\n".join(art) + "\n")

    fps = fps or avg_fps or 24

    try:
        if loop:
            while True:
                _play_animation(art, fps)
            
        else:
            _play_animation(art, fps)

    except KeyboardInterrupt:
        return
    
        

def _play_animation(art: list[str], fps: int) -> None:
    frame_duration = 1000.0 / fps

    for frame in art:
        sys.stdout.write("\033[H\033[J" + frame)
        sys.stdout.flush()
        time.sleep(frame_duration / 1000.0)


def _save_art(art: str | list[str], output: Path) -> None:
    with output.open(mode="w") as file:
        if isinstance(art, str):
            file.write(art)
        else:
            file.write("\n\n".join(art))

        file.write("\n")

