"""课程设计报告自检：版式、结构、图表编号与必填项。

用法：
    python tools/verify_report.py                       # 校验 deliverables 里的正式报告
    REPORT_DOCX=work/_report_preview.docx python tools/verify_report.py

退出码 0 表示全部通过；任何 FAIL 都会打印原因并以 1 退出。
"""

from __future__ import annotations

import os
import re
import sys
import zipfile
from pathlib import Path

import docx
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "deliverables" / "第14组_酒店客房预订与入住管理系统_报告.docx"
PATH = Path(os.environ.get("REPORT_DOCX", DEFAULT))
if not PATH.is_absolute():
    PATH = ROOT / PATH

results: list[tuple[bool, str]] = []


def check(cond: bool, msg: str):
    results.append((bool(cond), msg))


def main():
    if not PATH.exists():
        print(f"[FAIL] 找不到 {PATH}")
        return 1

    doc = docx.Document(str(PATH))
    paras = doc.paragraphs
    text = "\n".join(p.text for p in paras)
    headings = [
        p for p in paras if p.style.name in ("Heading 1", "Heading 2", "Heading 3")
    ]
    h1 = [p.text.strip() for p in headings if p.style.name == "Heading 1"]

    # ---- 章节结构
    for n in range(1, 7):
        check(any(t.startswith(f"第 {n} 章") for t in h1), f"存在第 {n} 章")
    check(any(t.strip() == "参考文献" for t in h1), "存在参考文献")

    # ---- 篇幅
    body_chars = sum(
        len(p.text)
        for p in paras
        if p.style.name not in ("Heading 1", "Heading 2", "Heading 3")
    )
    check(body_chars > 12000, f"正文不少于 12000 字（实际 {body_chars}）")

    # ---- 摘要
    m = re.search(r"摘\s*要", text)
    check(m is not None, "含摘要")
    if m:
        tail = text[m.end():]
        kw = tail.find("关键词")
        abstract = re.sub(r"\s", "", tail[:kw] if kw > 0 else tail[:400])
        check(150 <= len(abstract) <= 480, f"摘要长度合理（{len(abstract)} 字）")

    # ---- 图表编号
    caps = [p.text.strip() for p in paras if re.match(r"^(图|表) \d+-\d+", p.text.strip())]
    figs = [c for c in caps if c.startswith("图")]
    tabs = [c for c in caps if c.startswith("表")]
    check(len(tabs) >= 5, f"表格不少于 5 个（实际 {len(tabs)}）")
    check(len(figs) >= 20, f"插图不少于 20 幅（实际 {len(figs)}）")

    def seq_ok(caps_, prefix):
        seen = {}
        for c in caps_:
            mm = re.match(rf"{prefix} (\d+)-(\d+)", c)
            if not mm:
                continue
            ch, num = int(mm.group(1)), int(mm.group(2))
            seen.setdefault(ch, []).append(num)
        for ch, nums in seen.items():
            uniq = sorted(set(nums))  # 拆成多张面板的图会重复同一编号
            if uniq != list(range(1, len(uniq) + 1)):
                return False, f"{prefix} {ch}-* 编号不连续：{uniq}"
        return True, f"{prefix}编号连续"

    ok, msg = seq_ok(figs, "图")
    check(ok, msg)
    ok, msg = seq_ok(tabs, "表")
    check(ok, msg)

    # 每个图题/表题都应在正文里被引用（允许“表 3-3 至表 3-15”这类区间引用）
    body_wo_caps = "\n".join(
        p.text for p in paras if not re.match(r"^(图|表) \d+-\d+", p.text.strip())
    )
    covered = set()
    for m in re.finditer(r"(图|表) (\d+)-(\d+) 至\s*(?:\1 )?(\d+)-(\d+)", body_wo_caps):
        prefix, ch1, n1, ch2, n2 = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
        if ch1 == ch2:
            for n in range(n1, n2 + 1):
                covered.add(f"{prefix} {ch1}-{n}")
    missing = []
    for c in caps:
        key = c.split("　")[0]
        if key in covered or key in body_wo_caps:
            continue
        missing.append(key)
    check(not missing, f"图表均被正文引用（未引用：{missing[:5]}）" if missing else "图表均被正文引用")

    # ---- 占位符清除
    check("待补图" not in text, "没有遗留“待补图”占位")
    check("TODO" not in text and "TBD" not in text, "没有遗留 TODO/TBD")

    # ---- 页面与版式
    sec = doc.sections[0]
    check(abs(sec.page_width.cm - 21.0) < 0.05, f"纸张宽 {sec.page_width.cm:.2f} cm（A4）")
    check(abs(sec.page_height.cm - 29.7) < 0.05, f"纸张高 {sec.page_height.cm:.2f} cm（A4）")
    check(abs(sec.top_margin.cm - 2.54) < 0.05, "上边距 2.54 cm")
    check(abs(sec.left_margin.cm - 3.3) < 0.05, "左边距 3.3 cm")
    check(len(doc.sections) == 1, "全篇单节（A4 纵向）")

    body_ps = [
        p
        for p in paras
        if p.style.name == "Normal"
        and len(p.text) > 60
        and p.paragraph_format.first_line_indent == Pt(24)
    ]
    check(bool(body_ps), "存在正文段落（首行缩进 2 字符）")
    if body_ps:
        sample = body_ps[0]
        run = sample.runs[0]
        check(run.font.size == Pt(12), f"正文字号 {run.font.size.pt if run.font.size else '?'} 磅（12）")
        check(
            sample.paragraph_format.line_spacing == Pt(20),
            "正文行距固定 20 磅",
        )
        check(
            sample.paragraph_format.first_line_indent == Pt(24),
            "正文首行缩进 2 字符",
        )

    # ---- 页脚
    footer_xml = "\n".join(
        p._p.xml for p in doc.sections[0].footer.paragraphs
    )
    footer_text = "\n".join(p.text for p in doc.sections[0].footer.paragraphs)
    check("PAGE" in footer_xml or "fldChar" in footer_xml, "页脚含页码域")
    check("2024141460301" in footer_text, "页脚含学号 1")
    check("2024141460455" in footer_text, "页脚含学号 2")
    check("数据库系统原理" in footer_text, "页脚含课程名称")

    # ---- 封面字段
    head = text[:1500]
    for field in ("课题名称", "专业", "负责人", "组员", "指导教师", "提交时间"):
        check(field in head, f"封面含“{field}”")

    # ---- 参考文献
    refs = re.findall(r"^\[\d+\]", text, flags=re.M)
    check(len(refs) >= 6, f"参考文献不少于 6 条（实际 {len(refs)}）")

    # ---- 文档完整性（能被 zip 正常读取、图片数）
    with zipfile.ZipFile(PATH) as zf:
        media = [n for n in zf.namelist() if n.startswith("word/media/")]
    check(len(media) >= 20, f"内嵌图片不少于 20 张（实际 {len(media)}）")

    # ---- 输出
    passed = sum(1 for ok, _ in results if ok)
    for ok, msg in results:
        print(("  OK  " if ok else " FAIL ") + msg)
    print(f"\n结果：{passed} 项通过 / {len(results) - passed} 项失败　（{PATH.name}）")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
