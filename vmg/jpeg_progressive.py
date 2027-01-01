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
    """Yield (top, strip_array, top_pad) tile-row strips, ping-ponged.

    Band height equals tile strip height: one decode call per strip,
    into alternating preallocated buffers.  Strips partition the
    image logically, but raw tiles overlap physically: the last
    pad lines of strip A are duplicated into the beginning of
    strip B (its top pad), and the first pad lines of strip B
    complete strip A (its bottom pad).  A yielded strip stays
    valid until the strip after next, so upload must fence before
    then -- which the loader's per-tile fence already does.
    """
    buffers = [numpy.empty((strip_height + 2 * pad, jpeg.width,
                             jpeg.components), dtype=numpy.uint8)
               for _ in range(2)]

    def decode_into(buf, top):
        want = min(strip_height, jpeg.height - top)
        band = jpeg.read_band(want)
        if band is None:
            return 0
        buf[pad:pad + band.shape[0]] = band
        return band.shape[0]

    top = 0
    turn = 0
    want = decode_into(buffers[0], 0)
    while want:
        buf = buffers[turn % 2]
        other = buffers[(turn + 1) % 2]
        next_top = top + want
        bottom_pad = 0
        next_want = 0
        if next_top < jpeg.height:
            next_want = decode_into(other, next_top)
            bottom_pad = min(pad, next_want)
            buf[pad + want:pad + want + bottom_pad] = \
                other[pad:pad + bottom_pad]
            # Duplicate last pad lines of A into beginning of B.
            other[:pad] = buf[pad + want - pad:pad + want]
        top_pad = pad
        if top == 0:
            # Empty pad at the very top: replicate first proper row.
            buf[:pad] = buf[pad:pad + 1]
        if next_top >= jpeg.height and bottom_pad < pad:
            # Replicate last proper row into the bottom pad.
            buf[pad + want + bottom_pad:pad + want + pad] = \
                buf[pad + want - 1:pad + want]
            bottom_pad = pad
        yield top, buf[:pad + want + bottom_pad], top_pad
        top, want, turn = next_top, next_want, turn + 1
