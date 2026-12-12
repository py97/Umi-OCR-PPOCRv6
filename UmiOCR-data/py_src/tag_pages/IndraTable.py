# ========================================
# =============== 表格识别页 ===============
# ========================================

from PySide2.QtGui import QClipboard

from umi_log import logger
from .page import Page  # 页基类
from ..image_controller.image_provider import PixmapProvider  # 图片提供器

# Umi-OCR 是 Qt Quick 应用（QGuiApplication），精简版 PySide2 不含 QtWidgets。
# 与 ScreenshotOCR.py / utils.py 保持一致：直接实例化 QClipboard。
Clipboard = QClipboard()


def _tableUtil():
    """表格工具模块解析：优先用当前引擎插件自带的实现，
    兼容旧的 Indra 插件布局；都没有时返回 None（表格页仍可出纯文本）。"""
    import importlib
    for name in ("win_x64_LwPPOCR.table_util",):
        try:
            return importlib.import_module(name)
        except Exception:
            continue
    return None


class IndraTable(Page):
    def __init__(self, *args):
        super().__init__(*args)
        self._apiKey = "win_x64_LwPPOCR"
        self._api = None
        self._apiArgd = None
        self._msnToken = 0  # 任务令牌，msnStop() 自增作废在途任务

    # ========================= 【qml调用python】 =========================

    def ocrImgID(self, imgID, configDict):
        """QML 调用：对一张粘贴/截图图片做表格 OCR。"""
        self.callQmlInMain("setRunning", True)
        if not imgID or imgID.startswith("["):
            self.callQmlInMain("onTableError", "无效的图片")
            self.callQmlInMain("setRunning", False)
            return
        pixmap = PixmapProvider.getPixmap(imgID)
        if not pixmap:
            self.callQmlInMain("onTableError", "图片不存在")
            self.callQmlInMain("setRunning", False)
            return
        self._ocr(
            ("bytes", PixmapProvider.toBytes(pixmap)),
            imgID=imgID,
            configDict=configDict,
        )

    def ocrPaths(self, paths, configDict):
        """QML 调用：对一批文件路径做表格 OCR。"""
        self.callQmlInMain("setRunning", True)
        if not paths or len(paths) < 1:
            self.callQmlInMain("onTableError", "无有效图片")
            self.callQmlInMain("setRunning", False)
            return
        for p in paths:
            self._ocr(("path", p), imgPath=p, configDict=configDict)

    def msnStop(self):
        """QML 调用：停止当前表格任务。作废在途任务并复位运行状态。"""
        self._msnToken += 1
        self.callQmlInMain("setRunning", False)

    def copyText(self, text):
        """复制文本到剪贴板。"""
        Clipboard.setText(text or "")

    # ========================= 【OCR 执行】 =========================

    def _currentApiKey(self):
        """取全局 OCR 引擎的当前 apiKey（截图/批量/表格共用同一接口）。
        返回 apiKey 字符串，取不到时回退 Indra。"""
        try:
            from ..mission.mission_ocr import MissionOCR
            key = MissionOCR.getStatus().get("apiKey", "")
            return key or self._apiKey
        except Exception:
            return self._apiKey

    def _getApi(self, configDict):
        from ..ocr.api import getApiOcr
        apiKey = self._currentApiKey()
        argd = {
            "numThread": configDict.get("mission.ocr.numThread", 8),
            "table": True,
            "orient": configDict.get("mission.ocr.orient", True),
            "deskew": configDict.get("mission.ocr.deskew", True),
        }
        cacheKey = (apiKey, argd.get("numThread"))
        if self._api is None or self._apiArgd != cacheKey:
            # 重建前先释放旧引擎，避免模型内存累积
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

    def _ocr(self, src, imgID="", imgPath="", configDict=None):
        """后台线程执行 OCR，解析表格，回传 QML。
        跟随全局接口：Indra 走整页 Markdown 表格链路；其它引擎用通用结果重建表格。"""
        import threading

        token = self._msnToken

        def run():
            try:
                api, err = self._getApi(configDict or {})
                if token != self._msnToken:
                    return
                if not api:
                    self.callQmlInMain("onTableError", err)
                    return
                tables = []
                markdown = ""
                text = ""
                TU = _tableUtil()
                # 引擎自带整页 Page（含真表格）时优先使用
                if hasattr(api, "ocr_page"):
                    page, perr = api.ocr_page(src)
                    if perr:
                        self.callQmlInMain("onTableError", perr)
                        return
                    markdown = page.markdown or page.text
                    text = page.text
                    tables = TU.page_tables(page.markdown or "") if TU else []
                else:
                    # 其它引擎（SimdPaddleOCR …）：通用识别 + 几何重建
                    if src[0] == "path":
                        res = api.runPath(src[1])
                    elif src[0] == "bytes":
                        res = api.runBytes(src[1])
                    else:
                        res = api.runBase64(src[1])
                    if res.get("code") == 100:
                        tables = TU.tables_from_ocr_data(res.get("data", [])) if TU else []
                        text = "\n".join(d["text"] for d in res.get("data", []))
                        markdown = text
                    elif res.get("code") == 101:
                        text = markdown = ""
                    else:
                        self.callQmlInMain("onTableError", res.get("data", "[Error] 识别失败"))
                        return
                result = {
                    "tables": [
                        {
                            "rows": rows,
                            "markdown": md,
                            "html": html,
                            "tsv": tsv,
                        }
                        for rows, md, tsv, html in tables
                    ],
                    "markdown": markdown,
                    "text": text,
                }
                if token != self._msnToken:
                    return
                self.callQmlInMain(
                    "onTableGet", result, imgID or "", imgPath or ""
                )
            except Exception as e:
                logger.error(f"IndraTable._ocr 异常：{e}", exc_info=True)
                if token == self._msnToken:
                    self.callQmlInMain("onTableError", str(e))
            finally:
                if token == self._msnToken:
                    self.callQmlInMain("setRunning", False)

        threading.Thread(target=run, daemon=True).start()
