/* See jpeg_progressive.h. */
#include "jpeg_progressive.h"

#include <csetjmp>
#include <cstdio>
#include <cstdlib>
#include <cstring>

extern "C" {
#include <jpeglib.h>
}

namespace {

char g_error[JMSG_LENGTH_MAX] = "";

struct ErrorMgr {
    jpeg_error_mgr pub;
    std::jmp_buf jump;
};

void error_exit(j_common_ptr cinfo) {
    auto* err = reinterpret_cast<ErrorMgr*>(cinfo->err);
    (*cinfo->err->format_message)(cinfo, g_error);
    std::longjmp(err->jump, 1);
}

}  // namespace

struct ps_jpeg {
    jpeg_decompress_struct cinfo;
    ErrorMgr err;
    bool started = false;
    bool finished = false;
};

extern "C" {

ps_jpeg* ps_jpeg_open(const unsigned char* data, size_t len,
                      int* width, int* height, int* components) {
    auto* jpeg = static_cast<ps_jpeg*>(std::calloc(1, sizeof(ps_jpeg)));
    if (!jpeg) {
        std::snprintf(g_error, sizeof(g_error), "out of memory");
        return nullptr;
    }
    jpeg->cinfo.err = jpeg_std_error(&jpeg->err.pub);
    jpeg->err.pub.error_exit = error_exit;
    if (setjmp(jpeg->err.jump)) {
        jpeg_destroy_decompress(&jpeg->cinfo);
        std::free(jpeg);
        return nullptr;
    }
    jpeg_create_decompress(&jpeg->cinfo);
    jpeg_mem_src(&jpeg->cinfo, data, static_cast<unsigned long>(len));
    jpeg_read_header(&jpeg->cinfo, TRUE);
    jpeg->cinfo.out_color_space = JCS_RGB;
    jpeg_start_decompress(&jpeg->cinfo);
    jpeg->started = true;
    *width = static_cast<int>(jpeg->cinfo.output_width);
    *height = static_cast<int>(jpeg->cinfo.output_height);
    *components = jpeg->cinfo.output_components;
    return jpeg;
}

int ps_jpeg_read_rows(ps_jpeg* jpeg, unsigned char* dst, int max_rows) {
    if (!jpeg || jpeg->finished) return 0;
    if (setjmp(jpeg->err.jump)) return -1;
    const int stride = static_cast<int>(jpeg->cinfo.output_width) *
                       jpeg->cinfo.output_components;
    int rows = 0;
    while (rows < max_rows &&
           jpeg->cinfo.output_scanline < jpeg->cinfo.output_height) {
        JSAMPROW row = dst + rows * stride;
        rows += static_cast<int>(
            jpeg_read_scanlines(&jpeg->cinfo, &row, 1));
    }
    if (jpeg->cinfo.output_scanline >= jpeg->cinfo.output_height) {
        jpeg_finish_decompress(&jpeg->cinfo);
        jpeg->finished = true;
    }
    return rows;
}

void ps_jpeg_close(ps_jpeg* jpeg) {
    if (!jpeg) return;
    if (!jpeg->finished && jpeg->started) {
        // Abandoning mid-image: destroy without finishing is legal.
    }
    jpeg_destroy_decompress(&jpeg->cinfo);
    std::free(jpeg);
}

const char* ps_jpeg_last_error(void) { return g_error; }

}  // extern "C"
