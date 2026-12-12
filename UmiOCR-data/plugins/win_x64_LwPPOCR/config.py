# ===============================================
# PP-OCRv6（lw.PPOCR.C）插件 配置项
# 引擎：lw.PPOCR.C v1.3.0（纯 C，无 .NET 依赖）
# ===============================================

import os


def _getThreads():
    # CLS/REC 行级并发 worker，默认 min(CPU 核数, 4)
    return min(os.cpu_count() or 4, 4)


_threads = _getThreads()

globalOptions = {
    "title": "PP-OCRv6（lw.PPOCR.C）",
    "type": "group",
    "numThread": {
        "title": "识别并发数",
        "default": _threads,
        "min": 1,
        "max": 16,
        "isInt": True,
        "toolTip": "检测后的 CLS/REC 行级并发数，默认 min(CPU 核数, 4)。过高会争抢 CPU。",
    },
    "tableAutoCrop": {
        "title": "表格页整页优化",
        "default": True,
        "toolTip": "当一整页（正文+表格）被误判成一张表时，自动定位表格区域、裁剪后重新识别。"
                   "默认用 OCR 行几何推算区域（毫秒级），效果已足够。",
    },
    "layoutThreshold": {
        "title": "版面区域阈值",
        "default": 0.5,
        "min": 0.05,
        "max": 0.99,
        "isFloat": True,
        "toolTip": "版面分析时过滤区域的最低置信度，与模型 draw_threshold 默认 0.5 一致。",
    },
    "tableUseLayout": {
        "title": "用版面模型定位表格",
        "default": False,
        "toolTip": "开启后改用 PP-DocLayoutV3 版面模型定位表格区域，更准但很慢"
                   "（CPU 上约 40 秒/张），一般不需要。",
    },
}

localOptions = {
    "title": "文字识别（PP-OCRv6 · lw）",
    "type": "group",
    "model": {
        "title": "模型",
        "optionsList": [
            ["ppocrv6-tiny", "PP-OCRv6 tiny（默认，中文）"],
        ],
        "toolTip": "内置 PP-OCRv6 tiny 中文模型。可在插件 models 目录下加入 small/medium 的 det/cls/rec.onnx 与字典后使用。",
    },
    "angle": {
        "title": "纠正文本方向",
        "default": True,
        "toolTip": "启用方向分类，识别倾斜或倒置的文本。",
    },
    "maxSideLen": {
        "title": "限制图像边长",
        "optionsList": [
            [1280, "1280（默认）"],
            [960, "960（快速）"],
            [1600, "1600"],
            [1920, "1920"],
            [2560, "2560"],
            [4096, "4096"],
        ],
        "toolTip": "将边长大于该值的图片压缩，提高识别速度；过小会丢失小字。页面/截图识别建议 1280 以上。",
    },
}
