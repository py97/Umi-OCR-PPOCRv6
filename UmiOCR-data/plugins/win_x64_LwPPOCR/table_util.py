# ===============================================
# lw.PPOCR.C 插件 —— 表格工具（原 Indra 插件的通用转换helper，已去 Indra 依赖）
# 从 OrtOCR 产出的整页 Markdown 中提取 <table>，转换为：
#   - Markdown 表格
#   - HTML 表格（带格式，可直接粘贴进 Word/Excel）
#   - TSV（可直接粘贴进 Excel）
#   - 2D 列表（供页签表格控件展示）
# ===============================================

from __future__ import annotations

import re
import html as _html

_TABLE_RE = re.compile(r"<table>.*?</table>", re.S | re.I)
_ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_CELL_RE = re.compile(r"<t([hd])[^>]*>(.*?)</t\1>", re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")


def _cellText(raw: str) -> str:
    # 单元格内可能嵌套 <br>、<b> 等，去掉标签并反转义实体
    t = _TAG_RE.sub("", raw)
    t = _html.unescape(t)
    return " ".join(t.split()).strip()


_SEP_RE = re.compile(r"^:?-{2,}:?$")


def _extract_pipe_tables(text: str):
    """解析管道式 Markdown 表格：| a | b | / |---|---| / | 1 | 2 |"""
    out, rows = [], []
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and len(s) > 2:
            cells = [c.strip() for c in s[1:-1].split("|")]
            if cells and all((not c) or _SEP_RE.match(c) for c in cells):
                continue  # 分隔行
            rows.append(cells)
        else:
            if rows:
                out.append(rows)
                rows = []
    if rows:
        out.append(rows)
    return out


def extract_tables(markdown: str):
    """提取表格，返回 [rows]，rows 为 [[cell,...],...]。
    优先解析 HTML <table>，没有则按管道式 Markdown 表格解析。"""
    out = []
    for tb in _TABLE_RE.findall(markdown or ""):
        rows = []
        for row in _ROW_RE.findall(tb):
            cells = [_cellText(c) for _, c in _CELL_RE.findall(row)]
            if cells:
                rows.append(cells)
        if rows:
            out.append(rows)
    if not out:
        out = _extract_pipe_tables(markdown or "")
    return out


def rows_to_markdown(rows) -> str:
    """[[cell,...],...] → Markdown 表格字符串。首行作表头。"""
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    pad = [r + [""] * (ncol - len(r)) for r in rows]

    def line(cells):
        return "| " + " | ".join(c.replace("\n", " ").replace("|", "\\|") for c in cells) + " |"

    out = [line(pad[0]), "|" + "|".join(["---"] * ncol) + "|"]
    for r in pad[1:]:
        out.append(line(r))
    return "\n".join(out)


def rows_to_tsv(rows) -> str:
    return "\n".join("\t".join(c.replace("\n", " ") for c in r) for r in rows)


def rows_to_html(rows) -> str:
    out = ["<table>"]
    for i, r in enumerate(rows):
        tag = "th" if i == 0 else "td"
        out.append("<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in r) + "</tr>")
    out.append("</table>")
    return "".join(out)


def page_tables(markdown: str):
    """整页 Markdown → [(rows, markdown, tsv, html)]。"""
    result = []
    for rows in extract_tables(markdown):
        result.append((rows, rows_to_markdown(rows), rows_to_tsv(rows), rows_to_html(rows)))
    return result


# ---------------------------------------------------------------------------
# 任意引擎（PPOCRv6 / SimdPaddleOCR / Indra 通用模式）的表格重建
# 输入是 Umi 通用识别结果 res["data"] = [{text, box, score}, ...]
# 按“垂直重叠分行 + 水平间隙定列”重建网格。
# ---------------------------------------------------------------------------

def _group_rows(items):
    """按 box 的垂直重叠把文本块分组为行，行内按 x 从左到右。
    box 为 [[x0,y0],[x1,y0],[x1,y1],[x0,y1]] 四点格式。"""
    def y_center(b):
        return (b[0][1] + b[2][1]) / 2
    def h(b):
        return abs(b[2][1] - b[0][1])
    items = sorted(items, key=lambda d: y_center(d["box"]))
    rows = []
    for d in items:
        cy, hh = y_center(d["box"]), h(d["box"])
        placed = False
        for row in rows:
            # 与该行的参考中心足够接近即视为同一行
            rcy = sum(y_center(x["box"]) for x in row) / len(row)
            tol = max(hh, max(h(x["box"]) for x in row)) * 0.6
            if abs(cy - rcy) <= tol:
                row.append(d)
                placed = True
                break
        if not placed:
            rows.append([d])
    for row in rows:
        row.sort(key=lambda d: d["box"][0][0])
    return rows


def _columns_from_gaps(rows):
    """收集各行内相邻 cell 的水平间隙中点，做一维聚类；
    支持行数过半的簇即为列切线。返回升序的中点列表。"""
    row_h_sum, n_cells = 0.0, 0
    mids = []  # (中点x, 行索引)
    for ri, row in enumerate(rows):
        for d in row:
            row_h_sum += abs(d["box"][2][1] - d["box"][0][1])
            n_cells += 1
        for a, b in zip(row[:-1], row[1:]):
            gap = b["box"][0][0] - a["box"][2][0]
            if gap >= 0.5 * (row_h_sum / max(1, n_cells)):  # 明显的竖向空白
                mids.append(((a["box"][2][0] + b["box"][0][0]) / 2, ri))
    if not mids:
        return []
    avg_h = row_h_sum / max(1, n_cells)
    tol = max(5.0, 0.6 * avg_h)  # 同一条竖切线的容差
    mids.sort()
    n_rows = len(rows)
    # 一维聚类
    clusters = []  # [ [中点列表, 行号集合] ]
    for x, ri in mids:
        if clusters and x - clusters[-1][0][-1] <= tol:
            clusters[-1][0].append(x)
            clusters[-1][1].add(ri)
        else:
            clusters.append([[x], {ri}])
    cuts = []
    for xs, ris in clusters:
        if len(ris) >= max(2, int(0.5 * n_rows)):
            cuts.append(sum(xs) / len(xs))
    return sorted(cuts)


def tables_from_ocr_data(data):
    """用通用 OCR 结果（任意引擎）重建表格。
    返回 [(rows, markdown, tsv, html)]；无法识别为表格时返回 []。"""
    if not data:
        return []
    rows = _group_rows(data)
    if len(rows) < 2:
        return []
    multi = [r for r in rows if len(r) >= 2]
    if len(multi) < 2:  # 至少两行是多 cell 行才像表格
        return []
    cuts = _columns_from_gaps(rows)
    if not cuts:
        return []
    # 页面横向范围
    page_l = min(d["box"][0][0] for r in rows for d in r)
    page_r = max(d["box"][2][0] for r in rows for d in r)
    mids = cuts
    grid = []
    for row in rows:
        if len(row) == 1:
            d = row[0]
            x = (d["box"][0][0] + d["box"][2][0]) / 2
            ci = sum(1 for m in mids if x > m)
            cells = [""] * (len(mids) + 1)
            cells[ci] = d["text"]
            grid.append(cells)
        else:
            cells = [""] * (len(mids) + 1)
            for d in row:
                x = (d["box"][0][0] + d["box"][2][0]) / 2
                ci = sum(1 for m in mids if x > m)
                cells[ci] = (cells[ci] + " " + d["text"]).strip()
            grid.append(cells)
    ncol = max(len(r) for r in grid)
    if ncol < 2:  # 至少 2 列才像表格
        return []
    grid = [r + [""] * (ncol - len(r)) for r in grid]
    return [(grid, rows_to_markdown(grid), rows_to_tsv(grid), rows_to_html(grid))]
