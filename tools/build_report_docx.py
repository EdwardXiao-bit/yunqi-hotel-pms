"""生成课程设计报告 Word（A4 纵向）。

用法：
    python tools/build_report_docx.py                    # 写入 deliverables/…_报告.docx
    REPORT_DOCX_OUT=work/_report_preview.docx python tools/build_report_docx.py

正文素材在 tools/report_text.py，按章填写即可；未填写的章节（None）自动跳过，
因此可以“写一章、渲染一章”地增量推进。

版式参数见 docs/04-报告撰写规范.md：
    A4；上下 2.54 cm、左右 3.3 cm（版心 14.4 cm，小四每行 34 汉字）；
    正文宋体 12pt、行距固定 20 磅、首行缩进 2 字符；
    一级标题黑体 18pt（段前 12 后 6）、二级黑体 14pt、三级黑体 12pt；
    图题在下、五号宋体居中；表题在上、五号宋体居中，表格用三线表；
    页脚“课程名称 / 学生姓名 / 学生学号 + 第 N 页”。
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import report_text as T  # noqa: E402

OUT = Path(
    os.environ.get(
        "REPORT_DOCX_OUT",
        ROOT / "deliverables" / "第14组_酒店客房预订与入住管理系统_报告.docx",  # 命名同其他交付件，不带空格
    )
)
if not OUT.is_absolute():
    OUT = ROOT / OUT

SONG, HEI, KAI = "宋体", "黑体", "楷体"
BODY_PT = 12          # 小四
LINE_PT = 20          # 行距固定 20 磅
CONTENT_CM = 14.4     # 版心宽度


# ---------------------------------------------------------------- 字体与段落
def set_font(run, name=SONG, size=BODY_PT, bold=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)


def body(doc, text, indent=True, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=0):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(LINE_PT)
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.first_line_indent = Pt(BODY_PT * 2) if indent else Pt(0)
    p.alignment = align
    run = p.add_run(text)
    set_font(run)
    return p


def heading(doc, text, level=1):
    sizes = {1: 18, 2: 14, 3: 12}
    before = {1: 12, 2: 6, 3: 6}[level]
    after = {1: 6, 2: 4, 3: 3}[level]
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(LINE_PT if level > 1 else 26)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = True
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(text)
    set_font(run, HEI, sizes[level], bold=(level >= 2))
    run.font.color.rgb = RGBColor(0, 0, 0)
    # 让标题进入 Word 导航/目录：套用内置 Heading 样式名（外观由显式字体覆盖）
    style = doc.styles[f"Heading {level}"]
    style.font.color.rgb = RGBColor(0, 0, 0)
    p.style = style
    for r in p.runs:
        set_font(r, HEI, sizes[level], bold=(level >= 2))
        r.font.color.rgb = RGBColor(0, 0, 0)
    return p


def caption(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(16)
    pf.space_before = Pt(3)
    pf.space_after = Pt(6)
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = False
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    set_font(run, SONG, 10.5)
    return p


def figure(doc, path, cap, width_cm=CONTENT_CM, max_height_cm=19.0):
    """插图：默认按版心宽度铺满，纵向过长时按最大高度反算宽度，避免跨页或溢出。"""
    src = Path(path)
    if not src.is_absolute():
        src = ROOT / src
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6)
    pf.space_after = Pt(0)
    pf.keep_with_next = True
    if src.exists():
        try:
            from PIL import Image

            with Image.open(src) as img:
                w_px, h_px = img.size
            ratio = h_px / w_px if w_px else 1.0
            if width_cm * ratio > max_height_cm:
                width_cm = max_height_cm / ratio
        except Exception:  # noqa: BLE001 - 尺寸读不到就按默认宽度
            pass
        p.add_run().add_picture(str(src), width=Cm(width_cm))
    else:
        # 图未生成时留占位，保证可以先写文字、后补图
        print(f"[warn] 缺图 {path}，插入占位")
        run = p.add_run(f"〔待补图：{Path(path).name}〕")
        set_font(run, SONG, 10.5)
        run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
    caption(doc, cap)


def _cell_borders(cell, top=None, bottom=None):
    """显式声明四边：给定磅值的画细线，其余三边写 none，避免继承表格默认框线。"""
    tcpr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge, sz in (("top", top), ("left", None), ("bottom", bottom), ("right", None)):
        el = OxmlElement(f"w:{edge}")
        if sz:
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:color"), "000000")
        else:
            el.set(qn("w:val"), "none")
            el.set(qn("w:sz"), "0")
        borders.append(el)
    tcpr.append(borders)


def _set_table_borders_threeline(t, widths=None):
    """三线表：重写 tblPr（按 schema 顺序）为无框线 + 固定布局，并按 widths 重建 tblGrid。"""
    tbl = t._tbl
    tblpr = tbl.tblPr
    for child in list(tblpr):
        tblpr.remove(child)
    if widths:
        total = int(round(sum(widths) * 567))
        tblw = OxmlElement("w:tblW")
        tblw.set(qn("w:type"), "dxa")
        tblw.set(qn("w:w"), str(total))
        tblpr.append(tblw)
    jc = OxmlElement("w:jc")
    jc.set(qn("w:val"), "center")
    tblpr.append(jc)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        borders.append(el)
    tblpr.append(borders)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblpr.append(layout)
    look = OxmlElement("w:tblLook")
    look.set(qn("w:val"), "04A0")
    tblpr.append(look)
    if widths:
        old = tbl.find(qn("w:tblGrid"))
        if old is not None:
            tbl.remove(old)
        grid = OxmlElement("w:tblGrid")
        for w in widths:
            col = OxmlElement("w:gridCol")
            col.set(qn("w:w"), str(int(round(w * 567))))
            grid.append(col)
        tblpr.addnext(grid)


def table_caption(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(16)
    pf.space_before = Pt(8)
    pf.space_after = Pt(2)
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = True
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p.add_run(text), SONG, 10.5)
    return p


def table(doc, cap, header, rows, widths=None, font_pt=10.5):
    table_caption(doc, cap)
    t = doc.add_table(rows=1, cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    _set_table_borders_threeline(t, widths)
    hdr = t.rows[0].cells
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for i, text in enumerate(header):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(str(text))
        set_font(run, HEI, font_pt, bold=True)
        _cell_borders(hdr[i], top=12, bottom=6)
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            _cell_borders(cells[i])
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.alignment = (
                WD_ALIGN_PARAGRAPH.LEFT if i else WD_ALIGN_PARAGRAPH.CENTER
            )
            p.paragraph_format.first_line_indent = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(str(value))
            set_font(run, SONG, font_pt)
    if widths:
        for r in t.rows:
            for i, w in enumerate(widths):
                r.cells[i].width = Cm(w)
    for cell in t.rows[-1].cells:
        _cell_borders(cell, bottom=12)
    # 表后留一点空隙
    gap = doc.add_paragraph()
    gap.paragraph_format.space_after = Pt(0)
    gap.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    gap.paragraph_format.line_spacing = Pt(6)
    return t


def code_block(doc, sql):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.left_indent = Cm(0.5)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    pf.space_before = Pt(3)
    pf.space_after = Pt(6)
    run = p.add_run(sql)
    set_font(run, "Consolas", 9)
    return p


def bullet(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(LINE_PT)
    pf.left_indent = Pt(BODY_PT * 2)
    pf.first_line_indent = Pt(-BODY_PT)
    pf.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    run = p.add_run("· " + text)
    set_font(run)
    return p


# ---------------------------------------------------------------- 页面设置
def setup_section(section):
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.3)
    section.right_margin = Cm(3.3)


def add_page_field(paragraph):
    """插入 PAGE 域：begin / instrText / separate / 占位数字 / end，逐段设字体，避免域结果落回默认字体。"""
    for kind, text in (
        ("begin", None),
        ("instr", " PAGE "),
        ("separate", None),
        ("text", "1"),
        ("end", None),
    ):
        run = paragraph.add_run()
        set_font(run, SONG, 9)
        if kind in ("begin", "separate", "end"):
            fld = OxmlElement("w:fldChar")
            fld.set(qn("w:fldCharType"), kind)
            run._element.append(fld)
        elif kind == "instr":
            instr = OxmlElement("w:instrText")
            instr.set(qn("xml:space"), "preserve")
            instr.text = text
            run._element.append(instr)
        else:
            t = OxmlElement("w:t")
            t.text = text
            run._element.append(t)


def setup_footer(section):
    # 封面不带页码：首节首页页脚留空
    section.different_first_page_header_footer = True
    first = section.first_page_footer
    first.is_linked_to_previous = False
    first.paragraphs[0].text = ""

    footer = section.footer
    footer.is_linked_to_previous = False

    names = "　".join(f"{m[0]}（{m[2]}）" for m in T.MEMBERS)

    p1 = footer.paragraphs[0]
    p1.text = ""
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p1.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(0)
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(12)
    set_font(p1.add_run(f"数据库系统原理　{names}"), SONG, 8.5)

    p2 = footer.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p2.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(0)
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(12)
    set_font(p2.add_run("第 "), SONG, 9)
    add_page_field(p2)
    set_font(p2.add_run(" 页"), SONG, 9)


# ---------------------------------------------------------------- 封面与摘要
def build_cover(doc):
    for _ in range(2):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(6)
    set_font(p.add_run("四川大学《数据库系统原理》课程设计报告"), HEI, 16)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(60)
    p.paragraph_format.space_after = Pt(48)
    set_font(p.add_run(T.PROJECT_TITLE), HEI, 26, bold=True)

    rows = [
        ("课题名称", T.PROJECT_TITLE),
        ("专业", T.MAJOR),
        ("负责人", f"{T.MEMBERS[0][0]}（{T.MEMBERS[0][2]}）"),
        ("组员", "、".join(f"{m[0]}（{m[2]}）" for m in T.MEMBERS[1:])),
        ("组号", T.GROUP),
        ("指导教师", T.ADVISOR),
        ("提交时间", T.SUBMIT_DATE),
    ]
    for label, value in rows:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf = p.paragraph_format
        pf.space_before = Pt(6)
        pf.space_after = Pt(6)
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(28)
        set_font(p.add_run(f"{label}："), HEI, 14)
        set_font(p.add_run(value), KAI, 14)
    doc.add_page_break()


def build_abstract(doc):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(6)
    set_font(p.add_run(T.PROJECT_TITLE), HEI, 18, bold=True)

    for label, value, value_font in (
        ("专业：", T.MAJOR, SONG),
        ("学生：", "、".join(m[0] for m in T.MEMBERS), SONG),
        ("指导教师：", T.ADVISOR, SONG),
    ):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        set_font(p.add_run(label), HEI, 12)
        set_font(p.add_run(value), value_font, 12)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(6)
    set_font(p.add_run("摘　要"), HEI, 14, bold=True)

    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(10.5 * 2)
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(18)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_font(p.add_run(T.ABSTRACT), SONG, 10.5)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    set_font(p.add_run("关键词："), HEI, 10.5, bold=True)
    set_font(p.add_run(T.KEYWORDS), SONG, 10.5)

    doc.add_page_break()


# ---------------------------------------------------------------- 章节
PANEL_CM = 9.5  # 流程面板宽：一页放两张

GROUP_CM = 23.2      # 整组面板（含图题）目标总高；A4 版心 24.6 cm，留一点余量
CAPTION_CM = 0.62      # 每条图题占高


def panel_aspect(path):
    """面板图的长宽比（高 / 宽）。"""
    from PIL import Image

    with Image.open(ROOT / path) as im:
        w, h = im.size
    return h / w


def panel_group_width(panels, target_cm=GROUP_CM, cap_cm=CAPTION_CM, cap_w=PANEL_CM):
    """让整组面板 + 图题落在一页内所需的面板宽度（cm）。"""
    n = len(panels)
    total = sum(panel_aspect(x) for x in panels)
    return min(cap_w, max(6.0, (target_cm - cap_cm * n) / total))



_PANELS_CACHE = {}


def figure_panels(path):
    """图被拆成多张面板时，按 docs/images/report/flow-panels.json 展开。

    JSON 形如 {"fig3-2": {"panels": ["fig3-2a-….png", "fig3-2b-….png"]}}，
    键取文件名前两段（fig3-2）。没有记录就原样返回单张。
    """
    if not _PANELS_CACHE:
        p = ROOT / "docs/images/report/flow-panels.json"
        if p.exists():
            import json

            _PANELS_CACHE.update(json.loads(p.read_text(encoding="utf-8")))
    name = Path(path).name
    m = re.match(r"(fig\d+-\d+)", name)
    if not m or m.group(1) not in _PANELS_CACHE:
        return [path]
    base = Path(path).parent
    panels = _PANELS_CACHE[m.group(1)]["panels"]
    return [str(base / p) for p in panels]


def render_items(doc, items):
    for item in items:
        kind = item[0]
        if kind == "fig":
            panels = figure_panels(item[3])
            if len(panels) == 1:
                # 流程图/状态图排 9.5 cm 宽（一页两张），其余插图按版心铺满
                name = Path(item[3]).name
                narrow = name.startswith("fig3-") and name != "fig3-1-er.png"
                figure(doc, item[3], item[1] + "　" + item[2],
                       width_cm=PANEL_CM if narrow else CONTENT_CM)
            elif len(panels) == 2:
                # 两张的图：整组一页；宽度按整组总高反算，图题也 keepNext 卡住
                w = panel_group_width(panels)
                for i, panel in enumerate(panels, 1):
                    figure(doc, panel, f"{item[1]}　{item[2]}（{i}/{len(panels)}）",
                           width_cm=w)
                    if i < len(panels):
                        doc.paragraphs[-1].paragraph_format.keep_with_next = True
            else:
                # 三张及以上的图：从页顶起排，前一页放两张，余下的接正文
                doc.add_page_break()
                for i, panel in enumerate(panels, 1):
                    figure(doc, panel, f"{item[1]}　{item[2]}（{i}/{len(panels)}）",
                           width_cm=PANEL_CM)
        elif kind == "table":
            table(doc, item[1] + "　" + item[2], item[3], item[4],
                  widths=item[5] if len(item) > 5 else None)
        elif kind == "sql":
            code_block(doc, item[1])
        elif kind == "bullet":
            bullet(doc, item[1])
        elif kind == "tables_json":
            render_tables_json(doc, item[1], start=int(item[2]))


def render_tables_json(doc, rel_path, start=3):
    """从 tables.json 批量渲染 13 张表结构（表 x-3 起顺延）。"""
    import json

    path = ROOT / rel_path
    if not path.exists():
        print(f"[warn] 缺少 {rel_path}，跳过表结构")
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    for i, t in enumerate(data["tables"], start=start):
        table(
            doc,
            f"表 3-{i}　{t['title']}",
            ["字段名", "类型", "约束", "说明"],
            t["rows"],
            widths=[3.0, 3.0, 4.3, 4.1],
            font_pt=9,
        )


def render_section(doc, sec, level=2):
    heading(doc, f"{sec['no']}　{sec['title']}", level)
    for text in sec.get("paras", []):
        body(doc, text)
    render_items(doc, sec.get("items", []))
    for sub in sec.get("subs", []):
        render_section(doc, sub, level + 1)


def render_chapter(doc, chapter):
    heading(doc, f"第 {chapter['no']} 章　{chapter['title']}", 1)
    for sec in chapter.get("sections", []):
        render_section(doc, sec, 2)
    render_items(doc, chapter.get("extra", []))


def build_references(doc):
    if not T.REFERENCES:
        return
    heading(doc, "参考文献", 1)
    for i, ref in enumerate(T.REFERENCES, 1):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Pt(0)
        pf.left_indent = Pt(10.5 * 2)
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(16)
        pf.space_after = Pt(2)
        set_font(p.add_run(f"[{i}]　{ref}"), SONG, 10.5)


def main():
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = SONG
    style.font.size = Pt(BODY_PT)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), SONG)

    setup_section(doc.sections[0])
    setup_footer(doc.sections[0])

    build_cover(doc)
    build_abstract(doc)
    for chapter in T.CHAPTERS:
        render_chapter(doc, chapter)
    build_references(doc)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    size = OUT.stat().st_size
    print(f"已生成 {OUT.relative_to(ROOT) if OUT.is_relative_to(ROOT) else OUT}（{size} 字节）")
    print(f"章节：{[c['no'] for c in T.CHAPTERS]}；参考文献 {len(T.REFERENCES)} 条")


if __name__ == "__main__":
    main()
