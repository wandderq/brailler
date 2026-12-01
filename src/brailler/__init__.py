"""Braille-based text art generator."""
from importlib.metadata import version

from brailler.const import Dither
from brailler.generator import Params, generate_animation, generate_art

__version__ = version("brailler")
__all__ = ["Dither", "Params", "generate_animation", "generate_art"]
