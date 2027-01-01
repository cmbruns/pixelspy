"""Progressive JPEG decode via the C shim in csrc/jpeg_progressive.

The Python side is deliberately tiny: open, read row bands as raw
memory, close.  All libjpeg structures live in the shim.
"""
import ctypes
import logging

import numpy
import os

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
    _lib.ps_jpeg_read_strip.restype = ctypes.c_int
    _lib.ps_jpeg_read_strip.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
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
        """Next band as a memoryview of raw RGB bytes, or None.

        No numpy: buffers are raw memory presented by the shim API,
        adopted as-is.  Row stride is width * components.
        """
        if self.rows_read >= self.height:
            return None
        max_rows = min(max_rows, self.height - self.rows_read)
        stride = self.width * self.components
        band = ctypes.create_string_buffer(max_rows * stride)
        rows = self._lib.ps_jpeg_read_rows(
            self._handle, band, max_rows)
        if rows < 0:
            raise ValueError(self._lib.ps_jpeg_last_error().decode())
        self.rows_read += rows
        return memoryview(band)[:rows * stride]

    def close(self):
        if self._handle:
            self._lib.ps_jpeg_close(self._handle)
            self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def iter_strips(jpeg, strip_height: int, pad: int):
    """Yield (top, buffer, rows_with_pads, stride) strips, ping-ponged.

    Band height equals tile strip height.  All padding fiddling
    happens in the C shim; Python only alternates two raw buffers
    and adopts the memory the API presents -- no numpy arrays are
    allocated (views only).  A yielded buffer stays valid until the strip after
    next, so upload must fence before then.
    """
    stride = jpeg.width * jpeg.components
    buffers = [ctypes.create_string_buffer(
                   (strip_height + 2 * pad) * stride)
               for _ in range(2)]
    top = 0
    turn = 0
    while top < jpeg.height:
        buf = buffers[turn % 2]
        rows = jpeg._lib.ps_jpeg_read_strip(
            jpeg._handle, buf, strip_height, pad)
        if rows < 0:
            raise ValueError(jpeg._lib.ps_jpeg_last_error().decode())
        if rows == 0:
            break
        # Numpy view for convenience only: frombuffer over the raw
        # buffer, no zeros, no slicing copies.
        view = numpy.frombuffer(
            buf, dtype=numpy.uint8,
            count=(rows + 2 * pad) * stride).reshape(rows + 2 * pad, stride)
        yield top, view, rows + 2 * pad, stride
        top += rows
        turn += 1
