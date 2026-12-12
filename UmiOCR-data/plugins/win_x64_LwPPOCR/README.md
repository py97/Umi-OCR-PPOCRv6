# PP-OCRv6 插件（lw.PPOCR.C 版）

纯 C 推理运行时，替换原 SimdPaddleOCR（.NET）引擎。

## 特点

- **零运行时依赖**：不需要 .NET / Python 运行时 / OpenCV / ONNX Runtime
- **进程内直调**：ctypes 加载 `native/lw_ppocr_c.dll`，无子进程、无 HTTP、无端口
- **直读 ONNX**：官方 PP-OCRv6 模型无需格式转换
- 引擎：[lw.PPOCR.C](https://github.com/lxw112190/lw.PPOCR.C) v1.3.0（MIT）

## 基础文字识别

接口与原插件完全一致：`start / stop / runPath / runBytes / runBase64`，
返回 `{code, data}`，code=100 成功 / 101 无文字 / 102 输入错误。

## 扩展能力（插件 Api 公开方法）

| 方法 | 能力 | 模型 | 体积 |
| --- | --- | --- | --- |
| `detectOrientation(path)` | 整页扶正（0/90/180/270） | doc_ori/PP-LCNet_x1_0_doc_ori.onnx | 6.4 MB |
| `layoutRegions(path)` | 版面分析：类别(中文) + 置信度 + 阅读顺序 + 多边形 | layout/inference.onnx（PP-DocLayoutV3） | 124 MB |
| `layoutText(path)` | 版面分析的文本形式（作者 Demo 同款 `class=.. score=.. order=.. polygon=[..]`） | 同上 | — |
| `classifyTable(path)` | 表格分类（有线/无线） | table_cls/inference.onnx | 6.5 MB |
| `tableHtml(path)` | 表格识别 → HTML（含单元格文字） | slanet/encoder.onnx + decoder.bin | 7.7 MB |
| `unwarpImage(path, out)` | 文档展平 | uvdoc/inference.onnx | 30 MB |
| `detectSealText(path)` | 印章识别（曲线矫正 + 识别） | seal_det/inference.onnx | 4.5 MB |
| `recognizeLang(path, lang)` | 多语言识别 | multilingual/<lang>/inference.onnx | 11 × ~7.6 MB |

多语言语言代码：`en latin eslav cyrillic korean arabic devanagari te th ta el`

扩展能力按需懒加载：只调用基础识别时不会占用扩展模型内存。

## 表格识别页签

插件已实现 `ocr_page(src)`（与 Indra 插件同契约），界面的「表格识别」页签会直接走
SLANet_plus 的真表格链路，输出 `tables[]`（rows / markdown / tsv / html）。

- `src` 支持 `("path", 路径)` / `("bytes", 字节)` / `("base64", 串)`
- 返回轻量 Page：`.markdown`（Markdown 表格）、`.text`（纯文本）、`.lines`、`.html`、`.rows`
- `table_util.py` 内置表格转换（Markdown / TSV / HTML / 二维行），已从 Indra 插件解耦
- `py_src/tag_pages/IndraTable.py` 的表格工具解析优先取本插件，**不再依赖 Indra 插件**

### 整页优化（默认开启）

整页里既有正文又有表格时，SLANet 会把整页当成一张表。插件做了自动纠正：

1. 先按整页识别（快路径）
2. 若结果可疑（单元格里塞进 >40 字的段落，或识别行多而表格只有一两行）
3. 用 **OCR 行几何**推算表格区域（把含 ≥3 个单元格的连续行取包围盒）→ 裁剪 → 重新识别
4. 裁剪后「合并程度」更轻才采用，否则保留整页结果

实测：800×1000 的「标题+3 段正文+表格」整页图 **686 ms** 输出干净的 4×3 表格；
纯表格图 319 ms 走快路径不受影响。

配置项：
- `tableAutoCrop`（默认开）— 整页自动纠正
- `tableUseLayout`（默认关）— 改用 PP-DocLayoutV3 版面模型定位，更准但**CPU 上约 42 秒/张**，一般不需要

## 目录结构

```
win_x64_LwPPOCR/
├── __init__.py         插件声明
├── config.py           配置项
├── api_lwppocr.py      Api 类（基础识别 + 扩展方法）
├── lw_ext.py           扩展能力 ctypes 封装
├── native/             lw_ppocr_c.dll + VC/UCRT 运行时（4.5 MB）
└── models/
    ├── ppocrv6-tiny/   det.onnx / cls.onnx / rec.onnx / ppocr_keys.txt
    ├── doc_ori/  layout/  table_cls/  slanet/  uvdoc/  seal_det/
    └── multilingual/   en latin eslav cyrillic korean arabic devanagari te th ta el
```

## 体积

| 部分 | 体积 |
| --- | --- |
| native（DLL + VC/UCRT 运行时） | 4.5 MB |
| models/ppocrv6-tiny | 7.0 MB |
| models/ 扩展（doc_ori/table_cls/slanet/seal_det/uvdoc） | 55 MB |
| models/layout（PP-DocLayoutV3） | 124 MB |
| models/multilingual（11 语言） | 89 MB |
| **合计** | **约 280 MB** |

不需要的能力可直接删除对应模型目录，代码会返回 code=102 并提示缺哪个文件。

> **版面分析很慢**：PP-DocLayoutV3 在本机 CPU 上实测 **33–39 秒/张、峰值内存约 534 MB**
> （作者自带的 `lw-detect-ppm --layout-polygons` 同样是 33 秒，不是本插件的问题）。
> 所以它只作为按需能力：`tableUseLayout` 默认关闭，需要时再开。

## 已实测（2026-12-06）

- 基础识别与原引擎文本 **100% 一致**（16/16、15/15 行逐行相同）
- 整页扶正：rotate 90/180/270 → 90/180/270（score ≈0.92）
- 表格分类：有线表格 → label=0（score 0.945）
- 表格识别：HTML 正确还原「产品/数量/单价、苹果 120 3.5、香蕉 80 2.0…」
- 印章识别：检测印章内文字轮廓 → 曲线矫正 → 输出「合同专用」等
- 文档展平：600×800 BGR 输入输出同尺寸
- 版面分析：识别出标题、3 段正文、表格、脚注共 6 个区域，
  阅读顺序 22→49→99→115→135→209 单调，表格区域 score 0.972
- 多语言：en/latin/eslav/cyrillic/korean/th/devanagari/ta/te/el **逐字正确**；
  arabic 因测试样张缺少 RTL 连写，字符集正确但顺序反转（模型本身正常）


## 模型与原生库（不入库）

`models/`（275 MB）与 `native/`（4.5 MB）体积过大，未纳入本仓库，克隆后需自行放置：

- `native/lw_ppocr_c.dll` —— 取自 [lw.PPOCR.C v1.3.0 Release](https://github.com/lxw112190/lw.PPOCR.C/releases/tag/v1.3.0)
- `models/ppocrv6-tiny/` —— PP-OCRv6 tiny 的 det/cls/rec 与字典
- `models/{doc_ori,layout,table_cls,slanet,uvdoc,seal_det,multilingual}/` —— 扩展能力模型

缺少某个目录时，只是对应模式加载失败；基础识别只需 `models/ppocrv6-tiny`。
