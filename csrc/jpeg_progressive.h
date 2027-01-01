/* Progressive JPEG decode shim.
 *
 * Presents decoded scanline bands as plain memory blocks so the
 * Python side stays tiny: open, read rows, close.  All libjpeg
 * structures, setjmp error handling, and color conversion live
 * here, where the headers already describe them.
 */
#ifndef PIXELSPY_JPEG_PROGRESSIVE_H
#define PIXELSPY_JPEG_PROGRESSIVE_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32) || defined(__CYGWIN__)
#define PS_EXPORT __declspec(dllexport)
#else
#define PS_EXPORT __attribute__((visibility("default")))
#endif

typedef struct ps_jpeg ps_jpeg;

/* Open an in-memory JPEG.  On success returns a handle and fills
 * width/height/components (components is the output channel count,
 * always 3: RGB).  On failure returns NULL; ps_jpeg_last_error()
 * describes why.  The input buffer must outlive the handle. */
PS_EXPORT ps_jpeg* ps_jpeg_open(const unsigned char* data, size_t len,
                                int* width, int* height, int* components);

/* Decode up to max_rows scanlines into dst (row stride =
 * width * components bytes, tightly packed).  Returns rows decoded,
 * 0 at end of image, -1 on error. */
PS_EXPORT int ps_jpeg_read_rows(ps_jpeg* jpeg, unsigned char* dst,
                                int max_rows);

PS_EXPORT void ps_jpeg_close(ps_jpeg* jpeg);
PS_EXPORT const char* ps_jpeg_last_error(void);

#ifdef __cplusplus
}
#endif

#endif
