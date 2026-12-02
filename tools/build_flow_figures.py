# -*- coding: utf-8 -*-
"""用 PIL 画第 3 章的流程图与状态图：主干三列蛇形（每两行放一行主干 + 一行拒绝分支）。

设计取舍：mermaid 竖向布局把流程拉成 1600×2500 竖条，插进 A4 只能一张占一页。
这里改「3 列 × 偶数行主干 / 奇数行拒绝」的梳状布局：每个判定框正下方挂它自己的
拒绝提示，主干从左到右、到行尾经右侧空走廊折到下一行首列。成品长宽比落在
0.7–1.05，9.5 cm 宽时高 6.6–10 cm，一页两三张，图内字号约 7pt。
"""
from __future__ import annotations

import pathlib

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/images/report"
FONT_REG = "C:/Windows/Fonts/msyh.ttc"
FONT_BD = "C:/Windows/Fonts/msyhbd.ttc"

SCALE = 2
BW, BH = 248, 62
HGAP, VGAP = 52, 56
GUTTER = 46          # 右侧折返走廊
MARGIN = 34
F_TEXT, F_EDGE = 23, 19
BORDER, FILL, INK, DEC_FILL = (122, 139, 153), (247, 251, 253), (31, 42, 48), (255, 250, 240)


def font(size, bold=False):
    return ImageFont.truetype(FONT_BD if bold else FONT_REG, size * SCALE)


def wrap(text, fnt, limit):
    """折行：中文按字断，英文/数字/下划线连写的词整体不拆。"""
    import re

    out = []
    for part in text.split("\n"):
        line = ""
        for token in re.findall(r"[A-Za-z0-9_.\-/]+|\s+|.", part):
            cand = line + token
            if fnt.getlength(cand) > limit and line.strip():
                out.append(line.rstrip())
                line = "" if token.isspace() else token
            else:
                line = cand
        out.append(line.rstrip())
    return out


class Node:
    def __init__(self, key, text, kind="proc"):
        self.key, self.text, self.kind = key, text, kind
        self.row = self.col = 0
        self.x = self.y = 0
        self.w, self.h = BW * SCALE, BH * SCALE
        self.lines: list[str] = []


def layout(chain, errors, cols=3):
    """主干占偶数行，拒绝节点挂在判定框正下方的奇数行。"""
    rows = 0
    for i, n in enumerate(chain):
        n.row, n.col = (i // cols) * 2, i % cols
        rows = max(rows, n.row + 1)
    for parent, node, _lab in errors:
        node.row, node.col = parent.row + 1, parent.col
        rows = max(rows, node.row + 1)
    return rows


def measure(nodes):
    f = font(F_TEXT)
    for n in nodes:
        n.lines = wrap(n.text, f, n.w - 26 * SCALE)
        n.h = max(BH * SCALE, (len(n.lines) * 30 + 22) * SCALE)


def place(nodes, rows, cols):
    row_h = [0] * rows
    for n in nodes:
        row_h[n.row] = max(row_h[n.row], n.h)
    y, row_y = MARGIN * SCALE, []
    for r in range(rows):
        row_y.append(y)
        y += row_h[r] + VGAP * SCALE
    for n in nodes:
        n.x = MARGIN * SCALE + n.col * (BW * SCALE + HGAP * SCALE)
        n.y = row_y[n.row] + (row_h[n.row] - n.h) / 2
    return y - VGAP * SCALE + MARGIN * SCALE


def head(dr, pts, f_edge, label=None, dash=False):
    dr.line(pts, fill=BORDER, width=2 * SCALE, joint="curve")
    ax, ay = pts[-1]
    bx, by = pts[-2]
    if abs(ax - bx) > abs(ay - by):
        s = 1 if ax > bx else -1
        tri = [(ax, ay), (ax - 11 * SCALE * s, ay - 6 * SCALE), (ax - 11 * SCALE * s, ay + 6 * SCALE)]
    else:
        s = 1 if ay > by else -1
        tri = [(ax, ay), (ax - 6 * SCALE, ay - 11 * SCALE * s), (ax + 6 * SCALE, ay - 11 * SCALE * s)]
    dr.polygon(tri, fill=BORDER)
    if label:
        mid = pts[len(pts) // 2]
        w = f_edge.getlength(label)
        dr.rectangle([mid[0] - w / 2 - 3, mid[1] - 14 * SCALE,
                      mid[0] + w / 2 + 3, mid[1] + 2 * SCALE], fill="white")
        dr.text((mid[0] - w / 2, mid[1] - 13 * SCALE), label, font=f_edge, fill=(90, 105, 115))


def draw(chain, errors, extra, path, cols=3, rows=None, tags=None):
    nodes = chain + [e[1] for e in errors]
    measure(nodes)
    rows = rows or layout(chain, errors, cols)
    height = place(nodes, rows, cols)
    width = MARGIN * 2 * SCALE + cols * BW * SCALE + (cols - 1) * HGAP * SCALE + GUTTER * SCALE
    img = Image.new("RGB", (int(width), int(height)), "white")
    dr = ImageDraw.Draw(img)
    f_text, f_edge = font(F_TEXT), font(F_EDGE)

    for n in nodes:
        fill = DEC_FILL if n.kind == "decision" else FILL
        box = [n.x, n.y, n.x + n.w, n.y + n.h]
        radius = n.h / 2 if n.kind in ("start", "end") else 8 * SCALE
        dr.rounded_rectangle(box, radius=radius, fill=fill, outline=BORDER, width=2 * SCALE)
        ty = n.y + (n.h - len(n.lines) * 30 * SCALE) / 2 + 3 * SCALE
        for line in n.lines:
            lw = f_text.getlength(line)
            dr.text((n.x + (n.w - lw) / 2, ty), line, font=f_text, fill=INK)
            ty += 30 * SCALE

    labels = dict(tags or {})

    def clip(p, q):
        """从 a 卡片指向 b 卡片时的出入锚点。"""
        return p, q

    # 主干相连 + 行尾折返
    for a, b in zip(chain, chain[1:]):
        lab = labels.get((a.key, b.key))
        if b.row == a.row:
            p, q = (a.x + a.w, a.y + a.h / 2), (b.x, b.y + b.h / 2)
            head(dr, [p, q], f_edge, lab)
        else:
            # 跨行：从上一行卡片底部下来，沿左侧页边走到下一行（首列）左侧进入
            gx = MARGIN * SCALE * 0.30 + (a.row // 2) * 9 * SCALE
            band = VGAP * SCALE * 0.45
            p1 = (a.x + a.w / 2, a.y + a.h)
            p2 = (a.x + a.w / 2, a.y + a.h + band)
            p3 = (gx, a.y + a.h + band)
            p4 = (gx, b.y + b.h / 2)
            p5 = (b.x, b.y + b.h / 2)
            head(dr, [p1, p2, p3, p4, p5], f_edge, lab)

    # 拒绝分支
    for parent, node, lab in errors:
        p = (parent.x + parent.w / 2, parent.y + parent.h)
        q = (node.x + node.w / 2, node.y)
        head(dr, [p, q], f_edge, lab)

    for a, b, lab in extra:
        if b.row == a.row:
            p, q = (a.x + a.w, a.y + a.h / 2), (b.x, b.y + b.h / 2)
        elif b.row > a.row:
            p, q = (a.x + a.w / 2, a.y + a.h), (b.x + b.w / 2, b.y)
        else:
            p, q = (a.x + a.w / 2, a.y), (b.x + b.w / 2, b.y + b.h)
        head(dr, [p, q], f_edge, lab)

    img = img.resize((int(width / SCALE), int(height / SCALE)), Image.LANCZOS)
    img.save(path, dpi=(300, 300))
    print(f"  {path.name}  {img.size[0]}×{img.size[1]}  长宽比 {img.size[1] / img.size[0]:.2f}")


def N(key, text, kind="proc"):
    return Node(key, text, kind)


# ------------------------------------------------------------------ 各图
def f32():
    chain = [
        N("S", "开始：客户提交预订", "start"),
        N("V", "服务端校验\n日期·人数·手机号"),
        N("Q", "校验通过?", "decision"),
        N("A", "fn_available_rooms\n预检查可售房"),
        N("B", "房间可售?", "decision"),
        N("P", "逐日计价\n累加住宿总价"),
        N("T", "写 reservation\npending + online"),
        N("X", "数据库约束校验", "decision"),
        N("OK", "触发器生成逐日价快照与总额\n提示预订成功，等待前台确认"),
        N("Z", "结束", "end"),
    ]
    errors = [
        (chain[2], N("E1", "提示字段错误，回显原表单", "end"), "否"),
        (chain[4], N("E2", "提示不可售原因（已订/维修/重复）", "end"), "否"),
        (chain[7], N("E3", "23P01 / 23514 / 23505\n分别提示被订、封禁、重复提交", "end"), "冲突"),
    ]
    tags = {("Q", "A"): "是", ("B", "P"): "是", ("X", "OK"): "通过"}
    return chain, errors, [], tags


def f33():
    chain = [
        N("S", "预订管理：待确认 / 已确认", "start"),
        N("D", "前台选择动作", "decision"),
        N("C1", "确认：当前为待确认?", "decision"),
        N("C2", "status = confirmed\n房间占用保持"),
        N("X1", "取消：已入住?", "decision"),
        N("X2", "取消：入住日已过?", "decision"),
        N("X3", "status = cancelled\n释放房间占用"),
        N("N1", "未到店：当前已确认?", "decision"),
        N("N2", "未到店：入住日 ≤ 今天?", "decision"),
        N("N3", "status = no_show\n释放房间占用"),
        N("Z", "结束：条件更新落库", "end"),
    ]
    errors = [
        (chain[2], N("E1", "拒绝：仅待确认可确认", "end"), "否"),
        (chain[4], N("E2", "拒绝：请办理退房结算", "end"), "是"),
        (chain[5], N("E3", "拒绝：请改用未到店", "end"), "是"),
        (chain[7], N("E4", "拒绝：仅已确认可标记", "end"), "否"),
        (chain[8], N("E5", "拒绝：入住日未到", "end"), "否"),
    ]
    tags = {("D", "C1"): "确认", ("D", "X1"): "取消", ("X1", "X2"): "否",
            ("X2", "X3"): "否", ("C1", "C2"): "是", ("N1", "N2"): "是",
            ("N2", "N3"): "是"}
    return chain, errors, [], tags


def f34():
    chain = [
        N("S", "前台检索预订单", "start"),
        N("F", "找到预订?", "decision"),
        N("S1", "状态为已确认?", "decision"),
        N("S2", "入住日 ≤ 今天?", "decision"),
        N("R1", "房态维修/停用?", "decision"),
        N("R2", "房态清洁中?", "decision"),
        N("G", "登记入住人\n姓名·手机·证件"),
        N("P", "录入押金金额"),
        N("T", "事务：写入住记录\n记 deposit 流水\n订单置 checked_in"),
        N("U", "唯一约束校验", "decision"),
        N("OK", "入住成功\n（不改房态字段）", "end"),
    ]
    errors = [
        (chain[1], N("E1", "提示：无此单号 / 手机号", "end"), "否"),
        (chain[2], N("E2", "拒绝：请先确认 / 已办理过入住", "end"), "非已确认"),
        (chain[3], N("E3", "拒绝：入住日未到，需先改期", "end"), "否"),
        (chain[4], N("E4", "拒绝：先处理房态", "end"), "是"),
        (chain[5], N("E5", "清洁中拦截：先标记清洁完成", "end"), "是"),
        (chain[9], N("E6", "23505：该预订已有入住记录", "end"), "冲突"),
    ]
    tags = {("F", "S1"): "是", ("S1", "S2"): "是", ("S2", "R1"): "是",
            ("R1", "R2"): "否", ("R2", "G"): "否", ("U", "OK"): "通过"}
    return chain, errors, [], tags


def f35():
    chain = [
        N("S", "前台进入散客入住", "start"),
        N("A", "选择房间·日期·人数"),
        N("B", "离店 > 入住且入住 ≥ 今天?", "decision"),
        N("C", "房态清洁中或维修/停用?", "decision"),
        N("D", "fn_available_rooms 预检查"),
        N("E", "区间可售?", "decision"),
        N("F", "按手机号复用客户档案\n无则新建无账号档案"),
        N("G", "逐日计价 + 录入押金"),
        N("H", "事务：写 reservation\nchecked_in，来源 walk_in"),
        N("I", "写 check_in_record 与 deposit 流水"),
        N("OK", "散客入住成功", "end"),
    ]
    errors = [
        (chain[2], N("E1", "提示日期不合法", "end"), "否"),
        (chain[3], N("E2", "提示房间暂不可用", "end"), "是"),
        (chain[5], N("E3", "提示：已被预订或封禁", "end"), "否"),
    ]
    tags = {("B", "C"): "是", ("C", "D"): "否", ("E", "F"): "是"}
    return chain, errors, [], tags


def f36():
    chain = [
        N("S", "在住订单申请续住", "start"),
        N("Q1", "已入住?", "decision"),
        N("Q2", "新离店日更晚?", "decision"),
        N("Q3", "与其它订单重叠?", "decision"),
        N("Q4", "与封禁区间重叠?", "decision"),
        N("Q5", "房态不可用?", "decision"),
        N("U", "事务更新离店日\n触发器重算逐日价"),
        N("OK", "续住成功，提示新增金额", "end"),
    ]
    errors = [
        (chain[1], N("E1", "拒绝：非在住订单", "end"), "否"),
        (chain[2], N("E2", "拒绝：日期不合法", "end"), "否"),
        (chain[3], N("E3", "拒绝：房间已被预订", "end"), "是"),
        (chain[4], N("E4", "拒绝：有维修 / 停用", "end"), "是"),
        (chain[5], N("E5", "拒绝：房态需先恢复", "end"), "是"),
    ]
    tags = {("Q1", "Q2"): "是", ("Q2", "Q3"): "是", ("Q3", "Q4"): "否",
            ("Q4", "Q5"): "否", ("Q5", "U"): "否"}
    return chain, errors, [], tags


def f37():
    chain = [
        N("S", "打开在住订单结算页", "start"),
        N("A", "已办理退房?", "decision"),
        N("B", "按逐日价汇总房费"),
        N("C", "累加已登记服务费"),
        N("D", "本次新增项目与加收"),
        N("E", "应收 = 房费 + 服务费 + 加收"),
        N("F", "差额 = 应收 − 已收押金"),
        N("G", "差额为 0?", "decision"),
        N("H", "事务：写服务单与收款流水\n单价快照"),
        N("I", "回写退房时间与三段金额"),
        N("J", "订单置 checked_out\n房间置 cleaning"),
        N("OK", "结算完成，触发器记房态日志", "end"),
    ]
    errors = [
        (chain[1], N("E1", "拒绝：不可重复结算", "end"), "是"),
        (chain[7], N("E2", "提示补收 / 退款金额并回填表单", "end"), "≠0"),
    ]
    tags = {("A", "B"): "否", ("G", "H"): "等于 0"}
    return chain, errors, [], tags


def f38():
    """房态四态：手摆格子。"""
    chain = [
        N("IN", "初始", "start"),
        N("AV", "正常 available"),
        N("CL", "清洁中 cleaning"),
        N("MT", "维修中 maintenance"),
        N("DS", "已停用 disabled"),
        N("NOTE", "登记维修/停用前先查有效订单；\n区间重叠由数据库约束拦截，冲突报 23P01"),
    ]
    pos = {"IN": (0, 0), "AV": (0, 1), "CL": (0, 2), "MT": (1, 1), "DS": (1, 2), "NOTE": (2, 0)}
    for n in chain:
        n.row, n.col = pos[n.key]
    extra = [
        (chain[1], chain[2], "退房结算 / 置清洁中"),
        (chain[2], chain[1], "清洁完成"),
        (chain[1], chain[3], "登记维修"),
        (chain[3], chain[1], "结束维修"),
        (chain[1], chain[4], "登记停用"),
        (chain[4], chain[1], "结束停用"),
    ]
    return chain, [], extra, {("IN", "AV"): None}


def f39():
    chain = [
        N("IN", "初始", "start"),
        N("PD", "待确认"),
        N("CF", "已确认"),
        N("CI", "已入住"),
        N("CO", "已退房"),
        N("CA", "已取消"),
        N("NS", "未到店"),
    ]
    pos = {"IN": (0, 0), "PD": (0, 1), "CF": (0, 2), "CI": (1, 2), "CO": (2, 2),
           "CA": (1, 1), "NS": (1, 0)}
    for n in chain:
        n.row, n.col = pos[n.key]
    extra = [
        (chain[1], chain[2], "前台确认"),
        (chain[1], chain[5], "客户/前台取消"),
        (chain[2], chain[5], "入住日前取消"),
        (chain[2], chain[6], "入住日未到店"),
        (chain[2], chain[3], "办理入住"),
        (chain[3], chain[4], "退房结算"),
    ]
    return chain, [], extra, {("IN", "PD"): "客户提交"}


def f310():
    chain = [
        N("S", "管理员进入房型维护", "start"),
        N("A", "新建/编辑房型\n容量与标准价"),
        N("B", "新增价格方案\n起止日期 + 房价"),
        N("C", "与已有方案重叠?", "decision"),
        N("D", "写 rate_plan"),
        N("E", "EXCLUDE 校验", "decision"),
        N("F", "下单时逐晚匹配方案价\n未命中用标准价"),
        N("G", "触发器写 reservation_price\n逐日价快照"),
        N("H", "触发器汇总 total_amount"),
        N("OK", "后续调价不影响已确认价格", "end"),
    ]
    errors = [
        (chain[3], N("E1", "拒绝：区间重叠", "end"), "是"),
        (chain[5], N("E2", "23P01：回滚并提示区间冲突", "end"), "冲突"),
    ]
    tags = {("C", "D"): "否", ("E", "F"): "通过"}
    return chain, errors, [], tags


SPECS = {
    "fig3-2-flow-reserve.png": (f32, 3, None),
    "fig3-3-flow-manage.png": (f33, 3, None),
    "fig3-4-flow-checkin.png": (f34, 3, None),
    "fig3-5-flow-walkin.png": (f35, 3, None),
    "fig3-6-flow-extend.png": (f36, 3, None),
    "fig3-7-flow-checkout.png": (f37, 3, None),
    "fig3-8-flow-board.png": (f38, 3, 3),
    "fig3-9-state-reservation.png": (f39, 3, 3),
    "fig3-10-flow-price.png": (f310, 3, None),
}


def main():
    print("绘制流程图：")
    for name, (fn, cols, rows) in SPECS.items():
        chain, errors, extra, tags = fn()
        draw(chain, errors, extra, OUT / name, cols=cols, rows=rows, tags=tags)


if __name__ == "__main__":
    main()
