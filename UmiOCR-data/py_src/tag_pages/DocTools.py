# ========================================
# =============== 文档处理页 ===============
# 复刻 lw.PPOCR.C WinForms 文档工具：7 种模式
#   完整OCR / 整页方向 / 版面分析 / 表格分类 /
#   表格转HTML / 展平并识别 / 印章识别
# ========================================

import os
import tempfile
import threading

from PySide2.QtGui import QClipboard

from umi_log import logger
from .page import Page  # 页基类
from ..image_controller.image_provider import PixmapProvider  # 图片提供器

Clipboard = QClipboard()

# 模式标识（与 QML 下拉项一一对应）
MODES = ("ocr", "orient", "layout", "tablecls", "tablehtml", "unwarp", "seal")


class DocTools(Page):
    def __init__(self, *args):
        super().__init__(*args)
        self._apiKey = "win_x64_LwPPOCR"
        self._api = None
        self._apiArgd = None
        self._msnToken = 0  # 任务令牌，新任务自增使其失效
        self._runActive = False  # 是否有任务在跑（决定用不用独立引擎）
        self._tmpdir = None  # 本次运行的临时目录

    # ========================= 【qml调用python】 =========================

    def runImgID(self, imgID, mode, lang, orient):
        """QML 调用：对粘贴/截图图片执行指定模式。"""
        if not imgID or imgID.startswith("["):
            self.callQmlInMain("onDocError", "无效的图片")
            return
        pixmap = PixmapProvider.getPixmap(imgID)
        if not pixmap:
            self.callQmlInMain("onDocError", "图片不存在")
            return
        self._start(("bytes", PixmapProvider.toBytes(pixmap)), mode, lang, orient)

    def runPaths(self, paths, mode, lang, orient):
        """QML 调用：对文件路径执行指定模式（取第一张）。"""
        if not paths or len(paths) < 1:
            self.callQmlInMain("onDocError", "无有效图片")
            return
        self._start(("path", paths[0]), mode, lang, orient)

    def __del__(self):
        # 页面销毁时释放引擎并清理临时目录
        try:
            if self._api is not None:
                self._api.stop()
                self._api = None
        except Exception:
            pass
        try:
            self._cleanupTmp()
        except Exception:
            pass

    def msnStop(self):
        self._msnToken += 1
        self._runActive = False
        self.callQmlInMain("setRunning", False)

    def copyText(self, text):
        Clipboard.setText(text or "")

    # ========================= 【内部】 =========================

    def _currentApiKey(self):
        try:
            from ..mission.mission_ocr import MissionOCR
            key = MissionOCR.getStatus().get("apiKey", "")
            return key or self._apiKey
        except Exception:
            return self._apiKey

    def _getApi(self, lang, orient):
        from ..ocr.api import getApiOcr
        apiKey = self._currentApiKey()
        argd = {"lang": lang or "tiny", "angle": bool(orient), "maxSideLen": 1280, "numThread": 4}
        cacheKey = (apiKey, argd["lang"], argd["angle"])
        if self._api is None or self._apiArgd != cacheKey:
            # 换语言/整页扶正会重建引擎：先释放旧实例，否则模型内存会一直累积
            if self._api is not None:
                try:
                    self._api.stop()
                except Exception:
                    pass
                self._api = None
                self._apiArgd = None
            api = getApiOcr(apiKey, argd)
            if isinstance(api, str):
                return None, api
            msg = api.start(argd)
            if msg.startswith("[Error]"):
                return None, msg
            self._api = api
            self._apiArgd = cacheKey
        return self._api, ""

    def _cleanupTmp(self):
        if self._tmpdir:
            import shutil
            shutil.rmtree(self._tmpdir, ignore_errors=True)
            self._tmpdir = None

    def _materialize(self, src):
        """把 ("path", p) / ("bytes", b) 统一成磁盘路径（扩展能力接口按路径调用）。"""
        if src[0] == "path":
            return src[1]
        if self._tmpdir is None:
            self._tmpdir = tempfile.mkdtemp(prefix="umi-doc-")
        p = os.path.join(self._tmpdir, "page.png")
        with open(p, "wb") as f:
            f.write(src[1])
        return p

    def _start(self, src, mode, lang, orient):
        # 有任务在跑时新任务用独立引擎：共享引擎的锁会被旧任务（最长 23 秒）占住，
        # 界面点击就必须立刻响应，不能被排到旧任务后面。
        dedicated = self._runActive
        self._runActive = True
        self._msnToken += 1  # 自增即让在途旧任务的结果作废
        token = self._msnToken
        self.callQmlInMain("setRunning", True)
        threading.Thread(target=self._run,
                         args=(src, mode, lang, orient, token, dedicated), daemon=True).start()

    def _getApiDedicated(self, lang, orient):
        """独立引擎实例（不参与共享缓存，用于抢占式新任务）。"""
        from ..ocr.api import getApiOcr
        argd = {"lang": lang or "tiny", "angle": bool(orient),
                "maxSideLen": 1280, "numThread": 4}
        api = getApiOcr(self._currentApiKey(), argd)
        if isinstance(api, str):
            return None, api
        msg = api.start(argd)
        if isinstance(msg, str) and msg.startswith("[Error]"):
            return None, msg
        return api, ""

    def _run(self, src, mode, lang, orient, token, dedicated=False):
        try:
            api = None
            if dedicated:
                # 抢占式任务：用独立引擎，立刻开始，不等共享引擎的锁
                api, err = self._getApiDedicated(lang, orient)
            else:
                api, err = self._getApi(lang, orient)
            if token != self._msnToken:
                return
            if not api:
                self.callQmlInMain("onDocError", err)
                return

            # 只有按路径调用的扩展能力才需要落盘，避免每次都写一遍 PNG
            _pathBox = []

            def needPath():
                if not _pathBox:
                    _pathBox.append(self._materialize(src))
                return _pathBox[0]

            result = {"mode": mode, "text": "", "boxes": [], "html": "", "imagePath": ""}

            if mode == "ocr":
                if src[0] == "path":
                    res = api.runPath(src[1])
                else:
                    res = api.runBytes(src[1])
                if res.get("code") == 100:
                    data = res.get("data", [])
                    result["boxes"] = data
                    result["text"] = "\n".join(d["text"] for d in data)
                elif res.get("code") == 101:
                    result["text"] = ""
                else:
                    self.callQmlInMain("onDocError", res.get("data", "识别失败"))
                    return

            elif mode == "orient":
                r = api.detectOrientation(needPath())
                if r.get("code") == 100:
                    d = r["data"]
                    result["text"] = "原图方向：%s°   置信度：%.2f%%" % (d["degrees"], d["score"] * 100)
                else:
                    self.callQmlInMain("onDocError", r.get("data", "方向识别失败"))
                    return

            elif mode == "layout":
                r = api.layoutText(needPath())
                if r.get("code") == 100:
                    result["text"] = r["data"]["text"]
                    for reg in r["data"]["regions"]:
                        poly = reg.get("polygon") or []
                        if len(poly) >= 4:
                            box = [poly[0], poly[1], poly[2], poly[3]]
                        else:
                            b = reg["box"]
                            box = [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]
                        result["boxes"].append({
                            "text": "%s %.0f%%" % (reg["name"], reg["score"] * 100),
                            "box": box,
                            "score": reg["score"],
                        })
                else:
                    self.callQmlInMain("onDocError", r.get("data", "版面分析失败"))
                    return

            elif mode == "tablecls":
                r = api.classifyTable(needPath())
                if r.get("code") == 100:
                    d = r["data"]
                    result["text"] = "表格类型：%s   置信度：%.2f%%" % (
                        "有线" if d["wired"] else "无线", d["score"] * 100)
                else:
                    self.callQmlInMain("onDocError", r.get("data", "表格分类失败"))
                    return

            elif mode == "tablehtml":
                r = api.tableHtml(needPath())
                if r.get("code") == 100:
                    html = r["data"]["html"]
                    result["html"] = html
                    try:
                        from .table_util import extract_tables, rows_to_markdown
                        import sys
                        tu = sys.modules.get("win_x64_LwPPOCR.table_util")
                        if tu is None:
                            from win_x64_LwPPOCR import table_util as tu
                        tables = tu.extract_tables(html or "")
                        if tables:
                            result["text"] = tu.rows_to_markdown(max(tables, key=len))
                        else:
                            result["text"] = html
                    except Exception:
                        result["text"] = html
                else:
                    self.callQmlInMain("onDocError", r.get("data", "表格识别失败"))
                    return

            elif mode == "unwarp":
                if self._tmpdir is None:
                    self._tmpdir = tempfile.mkdtemp(prefix="umi-doc-")
                outp = os.path.join(self._tmpdir, "unwarped.png")
                r = api.unwarpImage(needPath(), outp)
                if r.get("code") == 100:
                    result["imagePath"] = outp
                    ocr = api.runPath(outp)
                    if ocr.get("code") == 100:
                        data = ocr.get("data", [])
                        result["boxes"] = data
                        result["text"] = "\n".join(d["text"] for d in data)
                    result["text"] = "已展平 %dx%d\n\n%s" % (
                        r["data"]["width"], r["data"]["height"], result["text"])
                else:
                    self.callQmlInMain("onDocError", r.get("data", "展平失败"))
                    return

            elif mode == "seal":
                r = api.detectSealText(needPath())
                if r.get("code") == 100:
                    items = r["data"]["items"]
                    if not items:
                        result["text"] = "未检测到印章文字"
                    else:
                        lines = []
                        for it in items:
                            lines.append("%s   (%.3f)" % (it["text"], it["score"]))
                        result["text"] = "\n".join(lines)
                        for it in items:
                            poly = it.get("polygon") or []
                            if len(poly) >= 4:
                                result["boxes"].append({
                                    "text": it["text"],
                                    "box": [poly[0], poly[1], poly[2], poly[3]],
                                    "score": it["score"],
                                })
                else:
                    self.callQmlInMain("onDocError", r.get("data", "印章识别失败"))
                    return

            else:
                self.callQmlInMain("onDocError", "未知模式：%s" % mode)
                return

            if token != self._msnToken:
                return
            self.callQmlInMain("onDocResult", result)

        except Exception as e:
            logger.error(f"DocTools._run 异常：{e}", exc_info=True)
            if token == self._msnToken:
                self.callQmlInMain("onDocError", str(e))
        finally:
            try:
                if dedicated and api is not None:
                    api.stop()  # 独立引擎用完即放，避免内存累积
            except Exception:
                pass
            # 只有仍是当前任务才复位界面状态，避免把正在跑的新任务关掉
            if token == self._msnToken:
                self._runActive = False
                self.callQmlInMain("setRunning", False)
