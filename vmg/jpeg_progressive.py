"""Progressive JPEG decode via the C shim in csrc/jpeg_progressive.

The Python side is deliberately tiny: open, read row bands as numpy
arrays, close.  All libjpeg structures live in the shim.
"""
import ctypes
import logging
import os

import numpy

logger = logging.getLogger(__name__)

_lib = None


def _load_lib():
    global _lib
    if _lib is not None:
        return _lib
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("jpeg_progressive.dll", "libjpeg_progressive.so",
                 "libjpeg_progressive.dylib"):
        path = os.path.join(here, "lib", name)
        if os.path.exists(path):
            _lib = ctypes.CDLL(path)
            break
    if _lib is None:
        raise OSError("jpeg_progressive shim library not found")
    _lib.ps_jpeg_open.restype = ctypes.c_void_p
    _lib.ps_jpeg_open.argtypes = [
        ctypes.c_char_p, ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int)]
    _lib.ps_jpeg_read_rows.restype = ctypes.c_int
    _lib.ps_jpeg_read_rows.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    _lib.ps_jpeg_close.argtypes = [ctypes.c_void_p]
    _lib.ps_jpeg_last_error.restype = ctypes.c_char_p
    return _lib


class ProgressiveJpeg:
    """Decode a JPEG in row bands, e.g. to upload tiles as they arrive."""

    def __init__(self, data: bytes):
        self._lib = _load_lib()
        self._data = data  # must outlive the handle
        width, height, components = (ctypes.c_int(), ctypes.c_int(),
                                     ctypes.c_int())
        self._handle = self._lib.ps_jpeg_open(
            data, len(data),
            ctypes.byref(width), ctypes.byref(height),
            ctypes.byref(components))
        if not self._handle:
            raise ValueError(self._lib.ps_jpeg_last_error().decode())
        self.width = width.value
        self.height = height.value
        self.components = components.value
        self.rows_read = 0

    def read_band(self, max_rows: int):
        """Next band as a (rows, width, components) uint8 array, or None."""
        if self.rows_read >= self.height:
            return None
        max_rows = min(max_rows, self.height - self.rows_read)
        band = numpy.empty((max_rows, self.width, self.components),
                           dtype=numpy.uint8)
        rows = self._lib.ps_jpeg_read_rows(
            self._handle, band.ctypes.data, max_rows)
        if rows < 0:
            raise ValueError(self._lib.ps_jpeg_last_error().decode())
        self.rows_read += rows
        return band[:rows]

    def close(self):
        if self._handle:
            self._lib.ps_jpeg_close(self._handle)
            self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def iter_strips(jpeg, strip_height: int, pad: int):
    """Yield (top, strip_array, top_pad) tile-row strips with overlap.

    Adjacent tile rows overlap by 2*pad rows (pad above and below
    each strip, matching TileCreateInfo pads).  A strip is complete
    only once pad rows of the *next* strip have decoded, so strips
    lag the decoder by pad rows; the retained tail is copied into
    the next strip's top pad.  First strip therefore displays after
    strip_height + pad rows, not the whole image.
    """
    top = 0
    tail = None  # last `pad` rows decoded, becomes next top pad
    while top < jpeg.height:
        want = min(strip_height, jpeg.height - top)
        # Rows to decode now: this strip plus next strip's top pad.
        decode_rows = want + (pad if top + want < jpeg.height else 0)
        band = jpeg.read_band(decode_rows)
        if band is None:
            break
        if tail is None:
            strip, top_pad = band, 0
        else:
            strip = numpy.concatenate([tail, band], axis=0)
            top_pad = pad
        # Carry 2*pad rows: next strip's top pad plus its first
        # pad rows, which the decoder has already passed.
        tail = (strip[top_pad + want - pad:]
                if pad and top + want < jpeg.height else None)
        yield top, strip, top_pad
        top += want
