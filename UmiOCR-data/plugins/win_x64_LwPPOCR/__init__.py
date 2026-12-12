# ===============================================
# PP-OCRv6 Umi-OCR 插件（lw.PPOCR.C 版）
# 引擎：lw.PPOCR.C v1.3.0（纯 C 推理运行时，MIT）
#   - 零运行时依赖：无 .NET / OpenCV / ONNX Runtime
#   - ctypes 进程内直调 lw_ppocr_c.dll，无子进程、无 HTTP
#   - 直读官方 PP-OCRv6 ONNX 模型，无需格式转换
# ===============================================

from . import config as lwppocr_config
from .api_lwppocr import Api

# 插件信息
PluginInfo = {
    # 插件组别
    "group": "ocr",
    # 全局配置
    "global_options": lwppocr_config.globalOptions,
    # 局部配置
    "local_options": lwppocr_config.localOptions,
    # 接口类
    "api_class": Api,
}
