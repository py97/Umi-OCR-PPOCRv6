# ===============================================
# PP-OCRv6 插件 Api 类（lw.PPOCR.C 纯 C 版）
#
# 引擎：lw.PPOCR.C v1.3.0（纯 C 推理运行时，MIT）
#   - 无 .NET / Python / OpenCV / ONNX Runtime 依赖
#   - ctypes 直接加载 lw_ppocr_c.dll，进程内调用，无子进程、无 HTTP
#   - 直接读取官方 PP-OCRv6 ONNX 模型（无需格式转换）
#
# 接口契约与旧 SimdPaddleOCR 插件完全一致：
#   start/stop/runPath/runBytes/runBase64 -> {code, data}
#   code=100 成功 / 101 无文字 / 102 输入错误 / 900 引擎异常
# ===============================================

import os
import io
import base64
import threading
import ctypes

# 插件所在目录（native / models 均位于此目录下）
PluginDir = os.path.dirname(os.path.abspath(__file__))
NativeDir = os.path.join(PluginDir, "native")
DllPath = os.path.join(NativeDir, "lw_ppocr_c.dll")
ModelsRoot = os.path.join(PluginDir, "models")

DefaultModelName = "ppocrv6-tiny"
DefaultNumThread = 4
DefaultMaxSideLen = 1280
DefaultUnclipRatio = 1.4   # 与 SimdPaddleOCR 2.2.0 的 tiny 默认一致，保证结果不变

# 内部标记：引擎调用异常，需要重建后重试
_CODE_ENGINE_ERROR = 900

# 结果缓冲容量（行数 / 文本字节），超出时按引擎返回的 required 值重试
_LINE_CAP = 4096
_TEXT_CAP = 1 << 20


# ---------------------------------------------------------------- C ABI 结构体

class _DetOpts(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("limit_side_length", ctypes.c_uint32),
        ("max_candidates", ctypes.c_uint32),
        ("use_dilation", ctypes.c_uint32),
        ("bitmap_threshold", ctypes.c_float),
        ("box_threshold", ctypes.c_float),
        ("unclip_ratio", ctypes.c_float),
        ("reserved", ctypes.c_uint32),
        ("max_model_file_size", ctypes.c_uint64),
        ("max_workspace_size", ctypes.c_uint64),
        ("max_tensor_size", ctypes.c_uint64),
        ("max_image_pixels", ctypes.c_uint64),
    ]


class _ClsOpts(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32),
        ("max_model_file_size", ctypes.c_uint64),
        ("max_workspace_size", ctypes.c_uint64),
        ("max_tensor_size", ctypes.c_uint64),
        ("max_image_pixels", ctypes.c_uint64),
    ]


class _RecOpts(ctypes.Structure):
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


class _OcrOpts(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("use_direction_classification", ctypes.c_uint32),
        ("classifier_threshold", ctypes.c_float),
        ("worker_count", ctypes.c_uint32),
        ("max_crop_pixels", ctypes.c_uint64),
        ("detector", _DetOpts),
        ("classifier", _ClsOpts),
        ("recognizer", _RecOpts),
    ]


class _Box(ctypes.Structure):
    _fields_ = [
        ("x1", ctypes.c_float), ("y1", ctypes.c_float),
        ("x2", ctypes.c_float), ("y2", ctypes.c_float),
        ("x3", ctypes.c_float), ("y3", ctypes.c_float),
        ("x4", ctypes.c_float), ("y4", ctypes.c_float),
        ("score", ctypes.c_float),
        ("reserved", ctypes.c_uint32),
    ]


class _OcrLine(ctypes.Structure):
    _fields_ = [
        ("box", _Box),
        ("recognition_score", ctypes.c_float),
        ("classification_score", ctypes.c_float),
        ("classification_label", ctypes.c_uint32),
        ("applied_rotation_degrees", ctypes.c_uint32),
        ("emitted_count", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32),
        ("text_offset", ctypes.c_uint64),
        ("text_length", ctypes.c_uint64),
    ]


class _OcrResult(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("line_count", ctypes.c_uint32),
        ("required_line_capacity", ctypes.c_uint32),
        ("detected_count", ctypes.c_uint32),
        ("detector_resized_width", ctypes.c_uint32),
        ("detector_resized_height", ctypes.c_uint32),
        ("reserved0", ctypes.c_uint32),
        ("reserved1", ctypes.c_uint32),
        ("required_text_capacity", ctypes.c_uint64),
    ]


class _LwErr(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("code", ctypes.c_int32),
        ("message", ctypes.c_char * 256),
    ]


# PP-DocLayoutV3 的 25 个类别（顺序与模型 label_list 一致）
LAYOUT_CLASSES_ZH = [
    "摘要", "算法", "旁注", "图表", "正文内容", "行间公式", "文档标题", "图题",
    "页脚", "页脚图片", "脚注", "公式编号", "页眉", "页眉图片", "图片",
    "行内公式", "数字", "段落标题", "参考文献", "参考内容", "印章",
    "表格", "文本", "竖排文本", "可见脚注",
]


def layoutClassName(cid):
    """版面类别 id -> 中文名；未知返回 class=N。"""
    try:
        i = int(cid)
        if 0 <= i < len(LAYOUT_CLASSES_ZH):
            return LAYOUT_CLASSES_ZH[i]
    except Exception:
        pass
    return "class=%s" % cid


_lib_cache = None


def _loadLib():
    """加载 lw_ppocr_c.dll 并声明函数签名（进程内仅加载一次）。"""
    global _lib_cache
    if _lib_cache is not None:
        return _lib_cache
    if not os.path.exists(DllPath):
        raise FileNotFoundError(f"引擎库缺失: {DllPath}")
    # 让 Windows 在 native 目录内解析 msvcp140 / vcruntime / api-ms-win-* 依赖
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(os.path.abspath(NativeDir))
    lib = ctypes.WinDLL(DllPath)

    lib.lw_ocr_options_init.argtypes = [ctypes.POINTER(_OcrOpts)]
    lib.lw_ocr_result_init.argtypes = [ctypes.POINTER(_OcrResult)]
    lib.lw_error_init.argtypes = [ctypes.POINTER(_LwErr)]
    lib.lw_ocr_create.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p,
        ctypes.POINTER(_OcrOpts), ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(_LwErr),
    ]
    lib.lw_ocr_create.restype = ctypes.c_int
    lib.lw_ocr_run_bgr_u8.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint64,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(_OcrLine), ctypes.c_uint32,
        ctypes.c_char_p, ctypes.c_uint64,
        ctypes.POINTER(_OcrResult), ctypes.POINTER(_LwErr),
    ]
    lib.lw_ocr_run_bgr_u8.restype = ctypes.c_int
    lib.lw_ocr_free.argtypes = [ctypes.c_void_p]
    lib.lw_status_string.argtypes = [ctypes.c_int]
    lib.lw_status_string.restype = ctypes.c_char_p
    _lib_cache = lib
    return lib


class Api:
    def __init__(self, globalArgd):
        self.globalArgd = globalArgd or {}
        self.lib = None
        self.handle = None
        self.engineArgs = None
        self._lines = (_OcrLine * _LINE_CAP)()
        self._text = ctypes.create_string_buffer(_TEXT_CAP)
        self._lastLines = None
        self._lastText = None
        self._lastCount = 0
        self._lock = threading.RLock()

    # -------------------------------------------------- 参数与路径

    def _combineArgs(self, argd):
        merged = {}
        merged.update(self.globalArgd or {})
        merged.update(argd or {})
        try:
            maxSideLen = int(merged.get("maxSideLen", DefaultMaxSideLen) or DefaultMaxSideLen)
        except (TypeError, ValueError):
            maxSideLen = DefaultMaxSideLen
        try:
            numThread = int(merged.get("numThread", DefaultNumThread) or DefaultNumThread)
        except (TypeError, ValueError):
            numThread = DefaultNumThread
        lang = str(merged.get("lang", "tiny") or "tiny")
        return {
            "model": merged.get("model", DefaultModelName) or DefaultModelName,
            "lang": lang,
            "angle": bool(merged.get("angle", True)),
            "maxSideLen": max(64, maxSideLen),
            "numThread": max(1, min(16, numThread)),
        }

    def _modelPaths(self, model, lang="tiny"):
        d = os.path.join(ModelsRoot, model)
        det = os.path.join(d, "det.onnx")
        cls = os.path.join(d, "cls.onnx")
        rec = os.path.join(d, "rec.onnx")
        keys = os.path.join(d, "ppocr_keys.txt")
        # 非 Tiny：复用 tiny 的 det/cls，REC 与字典换成对应语言包
        if lang and lang.lower() not in ("tiny", "zh", ""):
            ld = os.path.join(ModelsRoot, "multilingual", lang)
            lrec = os.path.join(ld, "inference.onnx")
            ldict = os.path.join(ld, "dict.txt")
            if os.path.exists(lrec) and os.path.exists(ldict):
                rec, keys = lrec, ldict
            else:
                raise FileNotFoundError(f"语言模型缺失: {ld}（可用: en/latin/eslav/korean/arabic/devanagari/te/th/ta/el/cyrillic）")
        for label, p in (("det", det), ("rec", rec), ("keys", keys)):
            if not os.path.exists(p):
                raise FileNotFoundError(f"模型文件缺失: {p}（可在插件 models 目录下添加 {model} 模型）")
        return det, cls, rec, keys

    # -------------------------------------------------- 引擎生命周期

    def _create(self, args):
        lib = _loadLib()
        det, cls, rec, keys = self._modelPaths(args["model"], args.get("lang", "tiny"))
        opts = _OcrOpts()
        lib.lw_ocr_options_init(ctypes.byref(opts))
        opts.use_direction_classification = 1 if (args["angle"] and os.path.exists(cls)) else 0
        opts.worker_count = args["numThread"]
        opts.detector.limit_side_length = args["maxSideLen"]
        opts.detector.unclip_ratio = DefaultUnclipRatio
        opts.recognizer.target_width = 960
        err = _LwErr()
        lib.lw_error_init(ctypes.byref(err))
        handle = ctypes.c_void_p()
        st = lib.lw_ocr_create(
            _u8(det), _u8(cls), _u8(rec), _u8(keys),
            ctypes.byref(opts), ctypes.byref(handle), ctypes.byref(err),
        )
        if st != 0:
            msg = err.message.decode("utf-8", "replace")
            raise RuntimeError(f"lw_ocr_create 失败(status={st}): {msg}")
        self.lib = lib
        self.handle = handle

    # 扩展能力的模型实例（懒加载，需要显式 close，否则重建引擎时会累积泄漏）
    _EXT_ATTRS = ("_ori", "_uw", "_tcls", "_ts", "_lay", "_seal", "_recs")

    def _closeExt(self):
        for name in self._EXT_ATTRS:
            obj = getattr(self, name, None)
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
                try:
                    setattr(self, name, None)
                except Exception:
                    pass

    def _destroy(self):
        # 先释放扩展模型（ONNX 会话 + 权重缓冲），再释放主引擎句柄
        self._closeExt()
        if self.handle is not None and self.lib is not None:
            try:
                self.lib.lw_ocr_free(self.handle)
            except Exception:
                pass
        self.handle = None

    def __del__(self):
        try:
            self._destroy()
        except Exception:
            pass

    # -------------------------------------------------- 公开接口

    def start(self, argd):
        with self._lock:
            try:
                newArgs = self._combineArgs(argd)
                if self.handle is not None and self.engineArgs == newArgs:
                    return ""
                self._destroy()
                self._create(newArgs)
                self.engineArgs = newArgs
                return ""
            except Exception as e:
                self._destroy()
                return f"[Error] OCR init fail: {e}"

    def stop(self):
        with self._lock:
            self._destroy()
            self.engineArgs = None

    def runPath(self, imgPath: str):
        return self._run(lambda: ImageLoader.open(imgPath))

    def runBytes(self, imageBytes):
        return self._run(lambda: ImageLoader.openBytes(imageBytes))

    def runBase64(self, imageBase64):
        try:
            if imageBase64.startswith("data:"):
                imageBase64 = imageBase64.split(",", 1)[1]
            imageBytes = base64.b64decode(imageBase64)
        except Exception as e:
            return {"code": 102, "data": f"[Error] Base64 解码失败：{e}"}
        return self.runBytes(imageBytes)

    # -------------------------------------------------- 内部执行

    def _run(self, loader):
        with self._lock:
            if self.handle is None:
                if self.engineArgs is None:
                    return {"code": 102, "data": "[Error] 引擎未启动。"}
                try:
                    self._create(self.engineArgs)
                except Exception as e:
                    return {"code": 102, "data": f"[Error] 引擎启动失败：{e}"}
            res = self._runOnce(loader)
            if res["code"] != _CODE_ENGINE_ERROR:
                return res
            # 引擎异常：重建一次并重试
            try:
                self._destroy()
                self._create(self.engineArgs)
            except Exception as e:
                self._destroy()
                return {"code": 102, "data": f"[Error] OCR init fail: 引擎重建失败 {e}"}
            res = self._runOnce(loader)
            if res["code"] == _CODE_ENGINE_ERROR:
                self._destroy()
                return {"code": 102, "data": res.get("data", "[Error] OCR run fail.")}
            return res

    def _prepareImage(self, loader):
        """加载 + 预处理 + 按 maxSideLen 缩放，返回 (bgr, w, h)。"""
        img = ImageLoader.prepare(loader())
        w, h = img.size
        if w <= 0 or h <= 0:
            raise ValueError("图片尺寸无效")
        limit = self.engineArgs.get("maxSideLen", DefaultMaxSideLen) if self.engineArgs else DefaultMaxSideLen
        max_side = max(w, h)
        if max_side > limit:
            scale = limit / max_side
            img = img.resize(
                (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                ImageLoader.LANCZOS,
            )
            w, h = img.size
        bgr = img.tobytes("raw", "BGR")
        if len(bgr) != w * h * 3:
            raise ValueError("图片数据长度异常")
        return bgr, w, h

    def _runOnce(self, loader):
        try:
            bgr, w, h = self._prepareImage(loader)
        except Exception as e:
            return {"code": 102, "data": f"[Error] 图片解析失败：{e}"}

        try:
            lines = self._recognize(bgr, w, h)
        except Exception as e:
            return {"code": _CODE_ENGINE_ERROR, "data": f"[Error] OCR engine exception: {e}"}

        if not lines:
            return {"code": 101, "data": ""}
        data = []
        for box, text, score in lines:
            data.append({
                "text": text,
                "box": [[int(round(box[0])), int(round(box[1]))],
                        [int(round(box[2])), int(round(box[3]))],
                        [int(round(box[4])), int(round(box[5]))],
                        [int(round(box[6])), int(round(box[7]))]],
                "score": round(float(score), 4),
            })
        return {"code": 100, "data": data}

    def _recognize(self, bgr, w, h):
        """调用 C 引擎，返回 [(box8, text, score), ...]。"""
        lib = self.lib
        arr = (ctypes.c_uint8 * len(bgr)).from_buffer_copy(bgr)
        lineCap = _LINE_CAP
        textCap = _TEXT_CAP
        lines = self._lines
        text = self._text
        for _ in range(2):  # 容量不足时扩容重试一次
            res = _OcrResult()
            lib.lw_ocr_result_init(ctypes.byref(res))
            err = _LwErr()
            lib.lw_error_init(ctypes.byref(err))
            st = lib.lw_ocr_run_bgr_u8(
                self.handle, arr, len(bgr), w, h, w * 3,
                lines, lineCap, text, textCap,
                ctypes.byref(res), ctypes.byref(err),
            )
            if st == 0:
                break
            # 容量不足：按引擎给出的所需容量扩容
            needLine = res.required_line_capacity
            needText = res.required_text_capacity
            if needLine > lineCap or needText > textCap:
                lineCap = max(lineCap, needLine)
                textCap = max(textCap, needText)
                lines = (_OcrLine * lineCap)()
                text = ctypes.create_string_buffer(textCap)
                self._lines = lines
                self._text = text
                continue
            msg = err.message.decode("utf-8", "replace")
            raise RuntimeError(f"lw_ocr_run 失败(status={st}): {msg}")

        # 保留原始行与文本缓冲，供表格文字回填等扩展能力复用
        self._lastLines = lines
        self._lastText = text
        self._lastCount = res.line_count
        raw = text.raw
        out = []
        for i in range(res.line_count):
            L = lines[i]
            s = raw[L.text_offset:L.text_offset + L.text_length].decode("utf-8", "replace")
            b = L.box
            out.append(((b.x1, b.y1, b.x2, b.y2, b.x3, b.y3, b.x4, b.y4), s, L.recognition_score))
        return out


    # -------------------------------------------------- 扩展能力：整页文档

    def lastRaw(self):
        """返回最近一次识别的原始 (lines 数组, text 缓冲, 行数)，供表格回填使用。"""
        return self._lastLines, self._lastText, self._lastCount



    # -------------------------------------------------- 扩展能力（文档级）
    #
    # 以下方法按需懒加载对应模型，未安装模型时返回 code=102 并说明缺哪个文件。

    def _extLib(self):
        from . import lw_ext as X
        if getattr(self, "_xlib", None) is None:
            self._xlib = X.lib(NativeDir, DllPath)
        return self._xlib, X

    def _extModel(self, *parts):
        p = os.path.join(ModelsRoot, *parts)
        if not os.path.exists(p):
            raise FileNotFoundError("扩展模型缺失: %s" % p)
        return p

    def _extImage(self, imgPath):
        img = ImageLoader.prepare(ImageLoader.open(imgPath))
        w, h = img.size
        return img.tobytes("raw", "BGR"), w, h

    def _extGuard(self, fn):
        try:
            return fn()
        except FileNotFoundError as e:
            return {"code": 102, "data": "[Error] %s" % e}
        except Exception as e:
            return {"code": 902, "data": "[Error] 扩展能力失败: %s" % e}

    def detectOrientation(self, imgPath):
        """整页扶正：返回文字方向（0/90/180/270）。"""
        def go():
            L, X = self._extLib()
            if getattr(self, "_ori", None) is None:
                self._ori = X.Orientation(L, self._extModel("doc_ori", "PP-LCNet_x1_0_doc_ori.onnx"))
            b, w, h = self._extImage(imgPath)
            deg, sc = self._ori.classify(b, w, h)
            return {"code": 100, "data": {"degrees": deg, "score": round(sc, 4)}}
        return self._extGuard(go)

    def unwarpImage(self, imgPath, outPath):
        """文档展平：把扭曲文档拉直，结果写回 outPath。"""
        def go():
            L, X = self._extLib()
            if getattr(self, "_uw", None) is None:
                self._uw = X.Unwarper(L, self._extModel("uvdoc", "inference.onnx"))
            b, w, h = self._extImage(imgPath)
            out = self._uw.run(b, w, h)
            from PIL import Image as _I
            _I.frombytes("RGB", (w, h), out, "raw", "BGR").save(outPath)
            return {"code": 100, "data": {"width": w, "height": h, "path": outPath}}
        return self._extGuard(go)

    def classifyTable(self, imgPath):
        """表格分类：0=有线表格，1=无线表格。"""
        def go():
            L, X = self._extLib()
            if getattr(self, "_tcls", None) is None:
                self._tcls = X.TableClassifier(L, self._extModel("table_cls", "inference.onnx"))
            b, w, h = self._extImage(imgPath)
            lab, sc = self._tcls.classify(b, w, h)
            return {"code": 100, "data": {"label": lab, "wired": lab == 0, "score": round(sc, 4)}}
        return self._extGuard(go)

    def tableHtml(self, imgPath):
        """表格识别：SLANet_plus 结构 + OCR 文字回填，返回 HTML。"""
        def go():
            L, X = self._extLib()
            if getattr(self, "_ts", None) is None:
                self._ts = X.TableStructure(
                    L, self._extModel("slanet", "encoder.onnx"), self._extModel("slanet", "decoder.bin"))
            r = self.runPath(imgPath)
            if r["code"] != 100:
                return r
            lines_arr, text_buf, cnt = self.lastRaw()
            b, w, h = self._extImage(imgPath)
            probs, boxes, n = self._ts.run(b, w, h)
            html = self._ts.html_with_text(probs, boxes, n, lines_arr, cnt, text_buf)
            return {"code": 100, "data": {"html": html, "steps": n, "lines": cnt}}
        return self._extGuard(go)

    def layoutRegions(self, imgPath):
        """版面分析：返回区域列表（类别/分数/框/阅读顺序）。"""
        def go():
            L, X = self._extLib()
            if getattr(self, "_lay", None) is None:
                self._lay = X.Layout(L, self._extModel("layout", "inference.onnx"))
            b, w, h = self._extImage(imgPath)
            rows, masks, n = self._lay.run(b, w, h)
            # 引擎输出固定 300 行缓冲；按阈值过滤真实区域并去重
            THRESH = float((self.globalArgd or {}).get("layoutThreshold", 0.5))
            seen = {}
            order_i = 0
            for i, r in enumerate(rows):
                sc = float(r[1])
                if sc < THRESH:
                    continue
                cid = int(r[0])
                box = (round(float(r[2]), 1), round(float(r[3]), 1),
                       round(float(r[4]), 1), round(float(r[5]), 1))
                key = (cid, box)
                if key in seen:
                    continue
                ordv = int(r[6])
                poly = None
                try:
                    poly = self._lay.polygon_of(masks, i, w, h, box)
                except Exception:
                    poly = None
                seen[key] = {
                    "class": cid,
                    "name": layoutClassName(cid),
                    "score": round(sc, 4),
                    "box": list(box),
                    "polygon": poly if poly else [[box[0], box[1]], [box[2], box[1]],
                                                  [box[2], box[3]], [box[0], box[3]]],
                    "order": ordv if ordv and ordv > 0 else None,
                }
            # 阅读顺序归一化为名次 1..N（与作者 Demo 的 order=1,2,3… 一致）；
            # 无有效顺序的区域（如图片）排到最后并保持 order=None
            ordered = [x for x in seen.values() if x["order"] is not None]
            unordered = [x for x in seen.values() if x["order"] is None]
            ordered.sort(key=lambda x: (x["order"], -x["score"]))
            for idx, x in enumerate(ordered, 1):
                x["order"] = idx
            regions = ordered + sorted(unordered, key=lambda x: -x["score"])
            return {"code": 100, "data": {"count": len(regions), "raw_rows": n,
                                          "regions": regions, "threshold": THRESH,
                                          "width": w, "height": h}}
        return self._extGuard(go)

    def layoutText(self, imgPath):
        """版面分析的文本形式（与作者 lw-detect-ppm --layout-polygons 输出一致），便于展示/复制。"""
        r = self.layoutRegions(imgPath)
        if r.get("code") != 100:
            return r
        d = r["data"]
        lines = []
        for reg in d["regions"]:
            ordv = reg["order"] if reg["order"] is not None else "-"
            poly = ",".join("(%.2f,%.2f)" % (p[0], p[1]) for p in reg["polygon"])
            lines.append("class=%d(%s) score=%.6f order=%s box=[%g,%g,%g,%g] polygon=[%s]" % (
                reg["class"], reg["name"], reg["score"], ordv,
                reg["box"][0], reg["box"][1], reg["box"][2], reg["box"][3], poly))
        lines.append("regions=%d image=%dx%d threshold=%g" % (
            d["count"], d["width"], d["height"], d["threshold"]))
        return {"code": 100, "data": {"text": "\n".join(lines),
                                      "count": d["count"],
                                      "regions": d["regions"]}}

    def detectSealText(self, imgPath):
        """印章识别：检测印章内文字轮廓 → 曲线矫正 → 逐条识别。"""
        def go():
            L, X = self._extLib()
            if getattr(self, "_seal", None) is None:
                self._seal = X.SealDetector(L, self._extModel("seal_det", "inference.onnx"))
            rec = X.Recognizer(L, self._extModel("ppocrv6-tiny", "rec.onnx"),
                               self._extModel("ppocrv6-tiny", "ppocr_keys.txt"))
            try:
                b, w, h = self._extImage(imgPath)
                polys = self._seal.detect(b, w, h)
                items = []
                for pts, sc0 in polys:
                    if len(pts) < 4:
                        continue
                    got = None
                    for mode in ("curve", "rect"):
                        try:
                            crop, cw, chh = (self._seal.rectify(b, w, h, pts) if mode == "curve"
                                             else self._seal.rectify_rect(b, w, h, pts))
                            if cw < 6 or chh < 6:
                                continue
                            txt, s2 = rec.recognize(crop, cw, chh)
                            if txt.strip():
                                got = {"text": txt.strip(), "score": round(s2, 4),
                                       "polygon": [[round(x, 1), round(y, 1)] for x, y in pts]}
                                break
                        except Exception:
                            continue
                    if got:
                        items.append(got)
                return {"code": 100, "data": {"count": len(items), "items": items}}
            finally:
                rec.close()
        return self._extGuard(go)

    def recognizeLang(self, imgPath, lang="en"):
        """多语言识别：lang 为 PP-OCRv5 语言代码（en/latin/eslav/korean/...）。"""
        def go():
            L, X = self._extLib()
            cache = getattr(self, "_recs", None)
            if cache is None:
                cache = self._recs = {}
            if lang not in cache:
                cache[lang] = X.Recognizer(
                    L, self._extModel("multilingual", lang, "inference.onnx"),
                    self._extModel("multilingual", lang, "dict.txt"))
            b, w, h = self._extImage(imgPath)
            txt, sc = cache[lang].recognize(b, w, h)
            return {"code": 100, "data": {"text": txt, "score": round(sc, 4), "lang": lang}}
        return self._extGuard(go)


    # -------------------------------------------------- 表格页签专用

    def _tableHtmlBgr(self, bgr, w, h):
        """对已预处理好的图像跑 SLANet 表格结构 + 文字回填，返回 HTML。"""
        L, X = self._extLib()
        if getattr(self, "_ts", None) is None:
            self._ts = X.TableStructure(
                L, self._extModel("slanet", "encoder.onnx"), self._extModel("slanet", "decoder.bin"))
        lines_arr, text_buf, cnt = self.lastRaw()
        probs, boxes, n = self._ts.run(bgr, w, h)
        return self._ts.html_with_text(probs, boxes, n, lines_arr, cnt, text_buf)

    @staticmethod
    def _tableRoiFromLines(raw_lines, w, h):
        """用 OCR 行几何推测表格区域：把多列的行聚在一起取包围盒。
        纯几何计算，毫秒级；不需要 layout 模型。返回 (x0,y0,x1,y1) 或 None。"""
        if not raw_lines:
            return None
        items = []
        for box, _txt, _sc in raw_lines:
            xs = (box[0], box[2], box[4], box[6])
            ys = (box[1], box[3], box[5], box[7])
            items.append({
                "x0": min(xs), "x1": max(xs),
                "y0": min(ys), "y1": max(ys),
                "cy": (min(ys) + max(ys)) / 2.0,
                "hh": max(1.0, max(ys) - min(ys)),
            })
        if not items:
            return None
        items.sort(key=lambda d: d["cy"])

        # 按垂直重叠聚成行
        rows = []
        for it in items:
            placed = False
            for row in rows:
                rcy = sum(x["cy"] for x in row) / len(row)
                tol = max(it["hh"], max(x["hh"] for x in row)) * 0.6
                if abs(it["cy"] - rcy) <= tol:
                    row.append(it)
                    placed = True
                    break
            if not placed:
                rows.append([it])

        # 多列行（>=3 个单元）视为表格行，连续段取并集
        multi = [r for r in rows if len(r) >= 3]
        if len(multi) < 2:
            return None
        x0 = min(x["x0"] for r in multi for x in r)
        x1 = max(x["x1"] for r in multi for x in r)
        y0 = min(x["y0"] for r in multi for x in r)
        y1 = max(x["y1"] for r in multi for x in r)
        return (x0, y0, x1, y1)

    def _cropBgr(self, bgr, w, h, roi, margin=8):
        """按 ROI 裁剪 BGR，返回 (bgr_crop, cw, ch, (ox, oy))；不合适时返回 None。"""
        x0, y0, x1, y1 = roi
        x0 = max(0, int(x0) - margin)
        y0 = max(0, int(y0) - margin)
        x1 = min(w, int(x1) + margin)
        y1 = min(h, int(y1) + margin)
        cw, ch = x1 - x0, y1 - y0
        if cw < 60 or ch < 40:
            return None
        # 几乎整页时不裁
        if cw * ch > w * h * 0.92:
            return None
        from PIL import Image as _I
        img = _I.frombytes("RGB", (w, h), bgr, "raw", "BGR").crop((x0, y0, x1, y1))
        return img.tobytes("raw", "BGR"), cw, ch, (x0, y0)

    def _locateTableRegion(self, bgr, w, h):
        """用版面分析定位表格区域（PP-DocLayoutV3 类别 21）。

        返回 (bgr_crop, cw, ch, (ox, oy)) 或 None（不裁剪）。
        版面模型缺失、无表格区域、区域过小或几乎整页时返回 None。
        """
        try:
            L, X = self._extLib()
            if getattr(self, "_lay", None) is None:
                p = os.path.join(ModelsRoot, "layout", "inference.onnx")
                if not os.path.exists(p):
                    return None
                self._lay = X.Layout(L, p)
            rows, _masks, _n = self._lay.run(bgr, w, h)
        except Exception:
            return None

        best = None
        for r in rows:
            if int(r[0]) != 21 or float(r[1]) < 0.50:
                continue
            x0, y0, x1, y1 = float(r[2]), float(r[3]), float(r[4]), float(r[5])
            area = max(0.0, x1 - x0) * max(0.0, y1 - y0)
            if area <= 0:
                continue
            if best is None or area > best[0]:
                best = (area, x0, y0, x1, y1)
        if best is None:
            return None

        area, x0, y0, x1, y1 = best
        page_area = float(w * h)
        # 区域太小（误检）或几乎覆盖整页（本来就只有表格）时不必裁剪
        if area < page_area * 0.05 or area > page_area * 0.92:
            return None

        m = 6
        x0 = max(0, int(x0) - m)
        y0 = max(0, int(y0) - m)
        x1 = min(w, int(x1) + m)
        y1 = min(h, int(y1) + m)
        if x1 - x0 < 40 or y1 - y0 < 40:
            return None

        from PIL import Image as _I
        img = _I.frombytes("RGB", (w, h), bgr, "raw", "BGR").crop((x0, y0, x1, y1))
        return img.tobytes("raw", "BGR"), x1 - x0, y1 - y0, (x0, y0)

    def _tableFromImage(self, bgr, w, h):
        """在当前图像上跑 识别 + SLANet，返回 (raw_lines, rows, markdown, html)。"""
        raw_lines = self._recognize(bgr, w, h)
        html = ""
        rows = []
        markdown = "\n".join(x[1] for x in raw_lines)
        try:
            html = self._tableHtmlBgr(bgr, w, h)
            from . import table_util as TU
            tables = TU.extract_tables(html or "")
            if tables:
                best = max(tables, key=len)
                # SLANet 有时会在首行输出一个全空的 colspan 行，去掉它
                while best and all(not c.strip() for c in best[0]):
                    best = best[1:]
                if best and len(best) >= 2 and max(len(r) for r in best) >= 2:
                    rows = best
                    markdown = TU.rows_to_markdown(rows)
        except Exception:
            html = ""
        return raw_lines, rows, markdown, html

    @staticmethod
    def _looksLikeWholePage(rows, raw_lines):
        """判断整页是否被当成了一张表（需要裁剪重试）。"""
        if not rows:
            return True
        longest = 0
        for r in rows:
            for c in r:
                if len(c) > longest:
                    longest = len(c)
        # 单元格里塞进了长段落 -> 明显是整页正文被合并（正常表格单元格很少超过 40 字）
        if longest >= 40:
            return True
        # 识别出很多行但表格只有一两行 -> 版面没被正确切分
        if len(raw_lines) >= 12 and len(rows) <= 2:
            return True
        return False

    def ocr_page(self, src):
        """表格页签专用：返回整页 Page（markdown 表格 + 文本 + 行）。

        src 形式与 IndraTable 约定一致：("path", 路径) / ("bytes", 字节) / ("base64", 串)。
        返回 (page, err)。
        """
        with self._lock:
            if self.handle is None:
                if self.engineArgs is None:
                    return None, "[Error] 引擎未启动。"
                try:
                    self._create(self.engineArgs)
                except Exception as e:
                    return None, f"[Error] 引擎启动失败：{e}"

            kind = src[0]
            val = src[1] if len(src) > 1 else ""
            if kind == "path":
                loader = lambda: ImageLoader.open(val)
            elif kind == "bytes":
                loader = lambda: ImageLoader.openBytes(val)
            elif kind == "base64":
                try:
                    raw = base64.b64decode(val.split(",", 1)[-1] if val.startswith("data:") else val)
                except Exception as e:
                    return None, f"[Error] Base64 解码失败：{e}"
                loader = lambda: ImageLoader.openBytes(raw)
            else:
                return None, "[Error] 不支持的来源类型。"

            try:
                bgr, w, h = self._prepareImage(loader)
            except Exception as e:
                return None, f"[Error] 图片解析失败：{e}"

            # 快路径：先按整页直接识别，避免每次都为版面分析付出代价
            try:
                raw_lines, rows, markdown, html = self._tableFromImage(bgr, w, h)
            except Exception as e:
                return None, f"[Error] OCR run fail: {e}"

            ox, oy = 0, 0
            autoCrop = True
            try:
                autoCrop = bool((self.globalArgd or {}).get("tableAutoCrop", True))
            except Exception:
                autoCrop = True

            # 整页被误当成一张表时，才定位表格区域并重跑
            if autoCrop and self._looksLikeWholePage(rows, raw_lines):
                crop = None
                # 快路径：从 OCR 行几何推 ROI（毫秒级）
                roi = self._tableRoiFromLines(raw_lines, w, h)
                if roi is not None:
                    crop = self._cropBgr(bgr, w, h, roi)
                # 慢路径：版面模型（PP-DocLayoutV3 在 CPU 上约 40s，默认关闭）
                if crop is None and bool((self.globalArgd or {}).get("tableUseLayout", False)):
                    crop = self._locateTableRegion(bgr, w, h)
                if crop is not None:
                    cbgr, cw, ch, (cx, cy) = crop
                    try:
                        craw, crows, cmd, chtml = self._tableFromImage(cbgr, cw, ch)
                        if crows and len(crows) >= 2:
                            def _worst(rs):
                                return max((len(c) for r in rs for c in r), default=0)
                            # 裁剪后「合并程度」更轻（最长单元格变短）才采用
                            if (not rows) or _worst(crows) < _worst(rows) or len(crows) > len(rows):
                                bgr, w, h, (ox, oy) = cbgr, cw, ch, (cx, cy)
                                raw_lines, rows, markdown, html = craw, crows, cmd, chtml
                    except Exception:
                        pass

            # 对外展示的行偏移回整页坐标；引擎内部仍用裁剪坐标做表格匹配
            if ox or oy:
                lines = [((b[0] + ox, b[1] + oy, b[2] + ox, b[3] + oy,
                           b[4] + ox, b[5] + oy, b[6] + ox, b[7] + oy), tt, sc)
                         for b, tt, sc in raw_lines]
            else:
                lines = raw_lines

            text = "\n".join(x[1] for x in raw_lines)

            page = _TablePage(markdown=markdown, text=text, lines=lines, html=html, rows=rows)
            return page, ""


class _TablePage:
    """表格页签使用的轻量 Page（对齐 Indra Page 的对外字段）。"""

    def __init__(self, markdown="", text="", lines=None, html="", rows=None):
        self.markdown = markdown or ""
        self.text = text or ""
        self.lines = lines or []
        self.html = html or ""
        self.rows = rows or []


def _u8(text):
    """路径转 UTF-8 bytes（引擎要求 UTF-8，内部自行转 UTF-16）。"""
    return text.encode("utf-8")


class ImageLoader:
    """使用 PIL 解码并预处理图片（PIL 已由 Umi-OCR 内置）。"""

    LANCZOS = 1

    @staticmethod
    def open(path):
        from PIL import Image
        return Image.open(path)

    @staticmethod
    def openBytes(data):
        from PIL import Image
        return Image.open(io.BytesIO(data))

    @staticmethod
    def prepare(img):
        """统一为 RGB：EXIF 转正、透明合成白底、其它模式转 RGB。"""
        from PIL import Image
        try:
            from PIL import ImageOps
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            return bg
        return img.convert("RGB")
