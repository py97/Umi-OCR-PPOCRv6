# -*- coding: utf-8 -*-
# ===============================================
# lw.PPOCR.C 扩展能力封装（文档级处理）
#
# 覆盖 v1.3.0 的全部扩展模型：
#   - 整页扶正   PP-LCNet_x1_0_doc_ori
#   - 文档展平   UVDoc
#   - 表格分类   PP-LCNet_x1_0_table_cls（有线/无线）
#   - 表格结构   SLANet_plus -> encoder.onnx + decoder.bin -> HTML
#   - 版面分析   PP-DocLayoutV3
#   - 印章识别   PP-OCRv4_mobile_seal_det + 矫正 + 识别
#   - 多语言识别 11 个 PP-OCRv5 REC 模型
#
# 全部通过 ctypes 直调 lw_ppocr_c.dll，进程内、无子进程。
# ===============================================

import os
import ctypes

# ---------------------------------------------------------------- 结构体

class LwPolygonPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float)]


SEAL_CALLBACK = ctypes.CFUNCTYPE(
    None, ctypes.c_void_p, ctypes.POINTER(LwPolygonPoint), ctypes.c_uint32, ctypes.c_float
)


class LwDetectionBox(ctypes.Structure):
    _fields_ = [
        ("x1", ctypes.c_float), ("y1", ctypes.c_float),
        ("x2", ctypes.c_float), ("y2", ctypes.c_float),
        ("x3", ctypes.c_float), ("y3", ctypes.c_float),
        ("x4", ctypes.c_float), ("y4", ctypes.c_float),
        ("score", ctypes.c_float),
        ("reserved", ctypes.c_uint32),
    ]


class LwDetectionResult(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("box_count", ctypes.c_uint32),
        ("required_box_capacity", ctypes.c_uint32),
        ("resized_width", ctypes.c_uint32),
        ("resized_height", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32),
        ("width_ratio", ctypes.c_float),
        ("height_ratio", ctypes.c_float),
    ]


class LwRecognitionResult(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("emitted_count", ctypes.c_uint32),
        ("score", ctypes.c_float),
        ("resized_width", ctypes.c_uint32),
        ("time_steps", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32),
        ("required_text_capacity", ctypes.c_uint64),
    ]


class LwRecognizerOptions(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("target_width", ctypes.c_uint32),
        ("reserved0", ctypes.c_uint32),
        ("reserved1", ctypes.c_uint32),
        ("max_model_file_size", ctypes.c_uint64),
        ("max_workspace_size", ctypes.c_uint64),
        ("max_tensor_size", ctypes.c_uint64),
        ("max_image_pixels", ctypes.c_uint64),
    ]


class LwOcrLine(ctypes.Structure):
    _fields_ = [
        ("box", LwDetectionBox),
        ("recognition_score", ctypes.c_float),
        ("classification_score", ctypes.c_float),
        ("classification_label", ctypes.c_uint32),
        ("applied_rotation_degrees", ctypes.c_uint32),
        ("emitted_count", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32),
        ("text_offset", ctypes.c_uint64),
        ("text_length", ctypes.c_uint64),
    ]


class LwError(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("code", ctypes.c_int32),
        ("message", ctypes.c_char * 256),
    ]


def _err_new(lib):
    e = LwError()
    lib.lw_error_init(ctypes.byref(e))
    return e


def _err_text(e):
    return e.message.decode("utf-8", "replace")


# ---------------------------------------------------------------- 库加载

_lib = None


def lib(native_dir, dll_path):
    global _lib
    if _lib is not None:
        return _lib
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(os.path.abspath(native_dir))
    L = ctypes.WinDLL(dll_path)

    L.lw_error_init.argtypes = [ctypes.POINTER(LwError)]
    L.lw_status_string.argtypes = [ctypes.c_int]
    L.lw_status_string.restype = ctypes.c_char_p

    # 整页扶正
    L.lw_document_orientation_create.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(LwError)]
    L.lw_document_orientation_create.restype = ctypes.c_int
    L.lw_document_orientation_classify_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_float), ctypes.POINTER(LwError)]
    L.lw_document_orientation_classify_bgr_u8.restype = ctypes.c_int
    L.lw_document_orientation_free.argtypes = [ctypes.c_void_p]

    # 文档展平
    L.lw_document_unwarper_create.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(LwError)]
    L.lw_document_unwarper_create.restype = ctypes.c_int
    L.lw_document_unwarper_run_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64, ctypes.c_uint32, ctypes.POINTER(LwError)]
    L.lw_document_unwarper_run_bgr_u8.restype = ctypes.c_int
    L.lw_document_unwarper_free.argtypes = [ctypes.c_void_p]

    # 表格分类（有线/无线）
    L.lw_table_classifier_create.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(LwError)]
    L.lw_table_classifier_create.restype = ctypes.c_int
    L.lw_table_classifier_classify_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_float), ctypes.POINTER(LwError)]
    L.lw_table_classifier_classify_bgr_u8.restype = ctypes.c_int

    # 表格结构
    L.lw_table_structure_create.argtypes = [
        ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(LwError)]
    L.lw_table_structure_create.restype = ctypes.c_int
    L.lw_table_structure_run_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float),
        ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(LwError)]
    L.lw_table_structure_run_bgr_u8.restype = ctypes.c_int
    L.lw_table_structure_format_html.argtypes = [
        ctypes.POINTER(ctypes.c_float), ctypes.c_uint32, ctypes.c_char_p,
        ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    L.lw_table_structure_format_html.restype = ctypes.c_int
    L.lw_table_structure_match_lines.argtypes = [
        ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float), ctypes.c_uint32,
        ctypes.POINTER(LwOcrLine), ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    L.lw_table_structure_match_lines.restype = ctypes.c_int
    L.lw_table_structure_format_html_with_text.argtypes = [
        ctypes.POINTER(ctypes.c_float), ctypes.c_uint32, ctypes.POINTER(LwOcrLine),
        ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint64,
        ctypes.c_char_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    L.lw_table_structure_format_html_with_text.restype = ctypes.c_int
    L.lw_table_structure_free.argtypes = [ctypes.c_void_p]

    # 版面分析
    L.lw_document_layout_create.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(LwError)]
    L.lw_document_layout_create.restype = ctypes.c_int
    L.lw_document_layout_run_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_float), ctypes.c_uint64, ctypes.POINTER(ctypes.c_int32),
        ctypes.POINTER(ctypes.c_int32), ctypes.c_uint64, ctypes.POINTER(LwError)]
    L.lw_document_layout_run_bgr_u8.restype = ctypes.c_int
    L.lw_document_layout_mask_polygon.argtypes = [
        ctypes.POINTER(ctypes.c_int32), ctypes.c_uint64, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_float), ctypes.POINTER(LwPolygonPoint), ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32)]
    L.lw_document_layout_mask_polygon.restype = ctypes.c_int
    L.lw_document_layout_free.argtypes = [ctypes.c_void_p]

    # 印章
    L.lw_seal_detector_create.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(LwError)]
    L.lw_seal_detector_create.restype = ctypes.c_int
    L.lw_seal_detector_detect_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        SEAL_CALLBACK, ctypes.c_void_p, ctypes.POINTER(LwDetectionResult), ctypes.POINTER(LwError)]
    L.lw_seal_detector_detect_bgr_u8.restype = ctypes.c_int
    L.lw_seal_rectify_bgr_u8.argtypes = [
        ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.POINTER(LwPolygonPoint), ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint64)]
    L.lw_seal_rectify_bgr_u8.restype = ctypes.c_int
    L.lw_seal_rectify_rectangle_bgr_u8.argtypes = L.lw_seal_rectify_bgr_u8.argtypes
    L.lw_seal_rectify_rectangle_bgr_u8.restype = ctypes.c_int
    L.lw_detector_free.argtypes = [ctypes.c_void_p]
    L.lw_ocr_free.argtypes = [ctypes.c_void_p]

    # 独立识别器（多语言）
    L.lw_recognizer_options_init.argtypes = [ctypes.POINTER(LwRecognizerOptions)]
    L.lw_recognizer_create.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(LwRecognizerOptions),
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(LwError)]
    L.lw_recognizer_create.restype = ctypes.c_int
    L.lw_recognizer_recognize_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_char_p, ctypes.c_uint64, ctypes.POINTER(LwRecognitionResult), ctypes.POINTER(LwError)]
    L.lw_recognizer_recognize_bgr_u8.restype = ctypes.c_int
    L.lw_recognizer_free.argtypes = [ctypes.c_void_p]

    _lib = L
    return L


def _check(st, err, L, what):
    if st != 0:
        name = L.lw_status_string(st)
        name = name.decode() if isinstance(name, bytes) else str(name)
        raise RuntimeError("%s 失败(status=%d %s): %s" % (what, st, name, _err_text(err)))


def _as_u8(bgr):
    return (ctypes.c_uint8 * len(bgr)).from_buffer_copy(bgr)


def _p(path):
    return path.encode("utf-8")


# ---------------------------------------------------------------- 整页扶正

class Orientation:
    def __init__(self, L, model):
        self.L = L
        self.h = ctypes.c_void_p()
        e = _err_new(L)
        st = L.lw_document_orientation_create(_p(model), ctypes.byref(self.h), ctypes.byref(e))
        _check(st, e, L, "lw_document_orientation_create")

    def classify(self, bgr, w, h):
        L = self.L
        arr = _as_u8(bgr)
        deg = ctypes.c_uint32(0)
        score = ctypes.c_float(0.0)
        e = _err_new(L)
        st = L.lw_document_orientation_classify_bgr_u8(
            self.h, arr, len(bgr), w, h, w * 3, ctypes.byref(deg), ctypes.byref(score), ctypes.byref(e))
        _check(st, e, L, "classify")
        return int(deg.value), float(score.value)

    def close(self):
        if self.h:
            self.L.lw_document_orientation_free(self.h)
            self.h = None


# ---------------------------------------------------------------- 文档展平

class Unwarper:
    def __init__(self, L, model):
        self.L = L
        self.h = ctypes.c_void_p()
        e = _err_new(L)
        st = L.lw_document_unwarper_create(_p(model), ctypes.byref(self.h), ctypes.byref(e))
        _check(st, e, L, "lw_document_unwarper_create")

    def run(self, bgr, w, h):
        L = self.L
        src = _as_u8(bgr)
        out = (ctypes.c_uint8 * len(bgr))()
        e = _err_new(L)
        st = L.lw_document_unwarper_run_bgr_u8(
            self.h, src, len(bgr), w, h, w * 3, out, len(bgr), w * 3, ctypes.byref(e))
        _check(st, e, L, "unwarp")
        return bytes(bytearray(out))

    def close(self):
        if self.h:
            self.L.lw_document_unwarper_free(self.h)
            self.h = None


# ---------------------------------------------------------------- 表格分类

class TableClassifier:
    def __init__(self, L, model):
        self.L = L
        self.h = ctypes.c_void_p()
        e = _err_new(L)
        st = L.lw_table_classifier_create(_p(model), ctypes.byref(self.h), ctypes.byref(e))
        _check(st, e, L, "lw_table_classifier_create")

    def classify(self, bgr, w, h):
        L = self.L
        arr = _as_u8(bgr)
        label = ctypes.c_uint32(0)
        score = ctypes.c_float(0.0)
        e = _err_new(L)
        st = L.lw_table_classifier_classify_bgr_u8(
            self.h, arr, len(bgr), w, h, w * 3, ctypes.byref(label), ctypes.byref(score), ctypes.byref(e))
        _check(st, e, L, "table classify")
        return int(label.value), float(score.value)  # 0=有线 1=无线

    def close(self):
        if self.h:
            self.L.lw_document_orientation_free(self.h)  # 同一 free 函数
            self.h = None


# ---------------------------------------------------------------- 表格结构

class TableStructure:
    ROWS = 501
    COLS = 50

    def __init__(self, L, encoder, decoder_bin):
        self.L = L
        dec = open(decoder_bin, "rb").read()
        self._dec = (ctypes.c_uint8 * len(dec)).from_buffer_copy(dec)
        self.h = ctypes.c_void_p()
        e = _err_new(L)
        st = L.lw_table_structure_create(
            _p(encoder), self._dec, len(dec), 488, 488, ctypes.byref(self.h), ctypes.byref(e))
        _check(st, e, L, "lw_table_structure_create")

    def run(self, bgr, w, h):
        L = self.L
        src = _as_u8(bgr)
        probs = (ctypes.c_float * (self.ROWS * self.COLS))()
        boxes = (ctypes.c_float * (self.ROWS * 8))()
        steps = ctypes.c_uint32(0)
        e = _err_new(L)
        st = L.lw_table_structure_run_bgr_u8(
            self.h, src, len(bgr), w, h, w * 3, probs, boxes, self.ROWS, ctypes.byref(steps), ctypes.byref(e))
        _check(st, e, L, "table structure")
        n = int(steps.value)
        return probs, boxes, n

    def html(self, probs, steps):
        L = self.L
        pptr = ctypes.cast(probs, ctypes.POINTER(ctypes.c_float))
        need = ctypes.c_uint32(0)
        st = L.lw_table_structure_format_html(pptr, steps, None, 0, ctypes.byref(need))
        if st != 0 and need.value == 0:
            _check(st, _err_new(L), L, "format_html(query)")
        buf = ctypes.create_string_buffer(need.value)
        st = L.lw_table_structure_format_html(pptr, steps, buf, need.value, ctypes.byref(need))
        if st != 0:
            raise RuntimeError("format_html 失败 status=%d" % st)
        return buf.value.decode("utf-8", "replace")

    def html_with_text(self, probs, boxes, steps, lines_arr, line_count, text_buf):
        """把 OCR 行按单元格匹配后填充文字，返回完整 HTML 表格。"""
        L = self.L
        pptr = ctypes.cast(probs, ctypes.POINTER(ctypes.c_float))
        bptr = ctypes.cast(boxes, ctypes.POINTER(ctypes.c_float))
        lines_ptr = ctypes.cast(lines_arr, ctypes.POINTER(LwOcrLine))
        assign = (ctypes.c_uint32 * max(line_count, 1))()
        e = _err_new(L)
        st = L.lw_table_structure_match_lines(pptr, bptr, steps, lines_ptr, line_count, assign)
        _check(st, e, L, "table match_lines")
        need = ctypes.c_uint32(0)
        text_bytes = len(text_buf.raw)
        st = L.lw_table_structure_format_html_with_text(
            pptr, steps, lines_ptr, assign, line_count, text_buf, text_bytes, None, 0, ctypes.byref(need))
        if st != 0 and need.value == 0:
            raise RuntimeError("format_html_with_text 查询失败 status=%d" % st)
        buf = ctypes.create_string_buffer(need.value)
        st = L.lw_table_structure_format_html_with_text(
            pptr, steps, lines_ptr, assign, line_count, text_buf, text_bytes, buf, need.value, ctypes.byref(need))
        if st != 0:
            raise RuntimeError("format_html_with_text 失败 status=%d" % st)
        return buf.value.decode("utf-8", "replace")

    def close(self):
        if self.h:
            self.L.lw_table_structure_free(self.h)
            self.h = None


# ---------------------------------------------------------------- 版面分析

class Layout:
    MAX_DET = 300
    MASK = 200

    def __init__(self, L, model):
        self.L = L
        self.h = ctypes.c_void_p()
        e = _err_new(L)
        st = L.lw_document_layout_create(_p(model), ctypes.byref(self.h), ctypes.byref(e))
        _check(st, e, L, "lw_document_layout_create")

    def run(self, bgr, w, h):
        L = self.L
        src = _as_u8(bgr)
        det = (ctypes.c_float * (self.MAX_DET * 7))()
        cnt = ctypes.c_int32(0)
        masks = (ctypes.c_int32 * (self.MAX_DET * self.MASK * self.MASK))()
        e = _err_new(L)
        st = L.lw_document_layout_run_bgr_u8(
            self.h, src, len(bgr), w, h, w * 3, det, len(det), ctypes.byref(cnt),
            masks, len(masks), ctypes.byref(e))
        _check(st, e, L, "document layout")
        n = int(cnt.value)
        rows = [tuple(float(det[i * 7 + k]) for k in range(7)) for i in range(n)]
        return rows, masks, n

    def polygon_of(self, masks, index, src_w, src_h, box):
        """从第 index 个区域的 200x200 掩膜提取主轮廓，坐标映射回原图。

        masks 为 run() 返回的 ctypes 数组；失败时返回 None。
        """
        L = self.L
        per = self.MASK * self.MASK
        addr = ctypes.addressof(masks) + index * per * 4
        ptr = ctypes.cast(addr, ctypes.POINTER(ctypes.c_int32))
        box4 = (ctypes.c_float * 4)(*[float(v) for v in box])
        cnt = ctypes.c_uint32(0)
        st = L.lw_document_layout_mask_polygon(
            ptr, per, int(src_w), int(src_h), box4, None, 0, ctypes.byref(cnt))
        if st != 0 or cnt.value == 0:
            return None
        pts = (LwPolygonPoint * cnt.value)()
        st = L.lw_document_layout_mask_polygon(
            ptr, per, int(src_w), int(src_h), box4, pts, cnt.value, ctypes.byref(cnt))
        if st != 0:
            return None
        return [[round(pts[i].x, 1), round(pts[i].y, 1)] for i in range(cnt.value)]

    def close(self):
        if self.h:
            self.L.lw_document_layout_free(self.h)
            self.h = None


# ---------------------------------------------------------------- 印章

class SealDetector:
    def __init__(self, L, model):
        self.L = L
        self.h = ctypes.c_void_p()
        e = _err_new(L)
        st = L.lw_seal_detector_create(_p(model), ctypes.byref(self.h), ctypes.byref(e))
        _check(st, e, L, "lw_seal_detector_create")

    def detect(self, bgr, w, h):
        """返回 [(points[(x,y)...], score), ...]，坐标为原图像素。"""
        L = self.L
        found = []

        @SEAL_CALLBACK
        def cb(ctx, pts, n, score):
            found.append(([(pts[i].x, pts[i].y) for i in range(n)], float(score)))

        arr = _as_u8(bgr)
        res = LwDetectionResult()
        res.struct_size = ctypes.sizeof(LwDetectionResult)
        e = _err_new(L)
        st = L.lw_seal_detector_detect_bgr_u8(
            self.h, arr, len(bgr), w, h, w * 3, cb, None, ctypes.byref(res), ctypes.byref(e))
        _check(st, e, L, "seal detect")
        return found

    @staticmethod
    def best(found, min_area=400.0):
        """挑面积最大、分数合理的印章轮廓。"""
        def area(pts):
            a = 0.0
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                a += x1 * y2 - x2 * y1
            return abs(a) * 0.5
        cand = [(area(p), s, p) for p, s in found if len(p) >= 4 and area(p) >= min_area]
        if not cand:
            return None, 0.0
        cand.sort(key=lambda x: x[0], reverse=True)
        return cand[0][2], cand[0][1]

    def rectify(self, bgr, w, h, points):
        """把印章多边形矫正成一条 BGR 文本行图，返回 (bytes, w, h)。"""
        L = self.L
        arr = _as_u8(bgr)
        pts = (LwPolygonPoint * len(points))()
        for i, (x, y) in enumerate(points):
            pts[i].x = float(x)
            pts[i].y = float(y)
        cw = ctypes.c_uint32(0)
        chh = ctypes.c_uint32(0)
        cb_ = ctypes.c_uint64(0)
        st = L.lw_seal_rectify_bgr_u8(arr, len(bgr), w, h, w * 3, pts, len(points),
                                      None, 0, ctypes.byref(cw), ctypes.byref(chh), ctypes.byref(cb_))
        if st != 0:
            raise RuntimeError("seal rectify 查询失败 status=%d" % st)
        cap = int(cb_.value)
        buf = (ctypes.c_uint8 * cap)()
        st = L.lw_seal_rectify_bgr_u8(arr, len(bgr), w, h, w * 3, pts, len(points),
                                      buf, cap, ctypes.byref(cw), ctypes.byref(chh), ctypes.byref(cb_))
        if st != 0:
            raise RuntimeError("seal rectify 失败 status=%d" % st)
        n = int(cb_.value)
        return bytes(bytearray(buf))[:n], int(cw.value), int(chh.value)

    def rectify_rect(self, bgr, w, h, points):
        """最小外接矩形裁切，用于曲线矫正识别失败时的重试。"""
        L = self.L
        arr = _as_u8(bgr)
        pts = (LwPolygonPoint * len(points))()
        for i, (x, y) in enumerate(points):
            pts[i].x = float(x)
            pts[i].y = float(y)
        cw = ctypes.c_uint32(0)
        chh = ctypes.c_uint32(0)
        cb_ = ctypes.c_uint64(0)
        st = L.lw_seal_rectify_rectangle_bgr_u8(arr, len(bgr), w, h, w * 3, pts, len(points),
                                                None, 0, ctypes.byref(cw), ctypes.byref(chh), ctypes.byref(cb_))
        if st != 0:
            raise RuntimeError("seal rectify_rect 查询失败 status=%d" % st)
        cap = int(cb_.value)
        buf = (ctypes.c_uint8 * cap)()
        st = L.lw_seal_rectify_rectangle_bgr_u8(arr, len(bgr), w, h, w * 3, pts, len(points),
                                                buf, cap, ctypes.byref(cw), ctypes.byref(chh), ctypes.byref(cb_))
        if st != 0:
            raise RuntimeError("seal rectify_rect 失败 status=%d" % st)
        n = int(cb_.value)
        return bytes(bytearray(buf))[:n], int(cw.value), int(chh.value)

    def close(self):
        if self.h:
            self.L.lw_detector_free(self.h)
            self.h = None


# ---------------------------------------------------------------- 独立识别器（多语言）

class Recognizer:
    def __init__(self, L, model, dict_path, target_width=960):
        self.L = L
        opts = LwRecognizerOptions()
        L.lw_recognizer_options_init(ctypes.byref(opts))
        opts.target_width = target_width
        self.h = ctypes.c_void_p()
        e = _err_new(L)
        st = L.lw_recognizer_create(_p(model), _p(dict_path), ctypes.byref(opts), ctypes.byref(self.h), ctypes.byref(e))
        _check(st, e, L, "lw_recognizer_create")

    def recognize(self, bgr, w, h):
        L = self.L
        arr = _as_u8(bgr)
        cap = 8192
        buf = ctypes.create_string_buffer(cap)
        res = LwRecognitionResult()
        res.struct_size = ctypes.sizeof(LwRecognitionResult)
        e = _err_new(L)
        st = L.lw_recognizer_recognize_bgr_u8(self.h, arr, len(bgr), w, h, w * 3, buf, cap, ctypes.byref(res), ctypes.byref(e))
        _check(st, e, L, "recognize")
        n = 0
        raw = buf.raw
        while n < len(raw) and raw[n] != 0:
            n += 1
        return raw[:n].decode("utf-8", "replace"), float(res.score)

    def close(self):
        if self.h:
            self.L.lw_recognizer_free(self.h)
            self.h = None
