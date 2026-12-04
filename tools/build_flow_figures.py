# -*- coding: utf-8 -*-
"""第 3 章 9 张流程图：竖向主干 + 右侧异常栏的正交排版。

设计约束（针对“图上文字小、连线绕、分支压字”三处旧问题）：
- 单一路径方向：主干自上而下一条直线，判定框“是”向下、“否”向右进异常栏；
- 异常栏在主干右侧单独成列，短横线接入，不跨行、不压节点；
- 所有连线正交，除“选择动作”三分支外不出现折返线；
- 字号 28 设计像素，成图 2 倍超采样、300 dpi，插入 14.4 cm 版心后约 9.5 pt。

运行：python tools/build_flow_figures.py
输出：docs/images/report/fig3-*.png（9 张，文件名与报告引用一致）
"""
from __future__ import annotations

import pathlib
import re

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/images/report"

S = 2                      # 超采样倍数
FS = 28                    # 正文字号（设计像素）
FS_SMALL = 23              # 连线标签字号
LH = 36                    # 行高
M = 22                     # 画布外边距
SPINE_W = 520              # 主干节点宽
ERR_W = 520                # 异常节点宽
CGAP = 76                  # 主干与异常栏的间距
VGAP = 18                  # 主干相邻节点的竖向间距
ERR_GAP = 8                # 异常栏纵向间距
W = M + SPINE_W + CGAP + ERR_W + M

INK = "#1f2a30"
SUB = "#4a5a64"
EDGE = "#42525c"
PROC_FILL, PROC_STROKE = "#f3f7f9", "#5d707b"
DEC_FILL, DEC_STROKE = "#fdf3e0", "#a8802f"
ERR_FILL, ERR_STROKE = "#fbf0f0", "#a65b5b"
SUCC_FILL, SUCC_STROKE = "#eef6ef", "#5c7a62"
TERM_FILL, TERM_STROKE = "#eaf0f4", "#4f6472"
NOTE_FILL, NOTE_STROKE = "#ffffff", "#98a6ae"

F_REG = "C:/Windows/Fonts/msyh.ttc"
F_BOLD = "C:/Windows/Fonts/msyhbd.ttc"

_MEASURE = ImageFont.truetype(F_REG, FS)
_MEASURE_B = ImageFont.truetype(F_BOLD, FS)
_SMALL = ImageFont.truetype(F_REG, FS_SMALL)


def tw(s: str, bold: bool = False) -> float:
    return float((_MEASURE_B if bold else _MEASURE).getlength(s))


def wrap(text: str, limit: float, bold: bool = False) -> list[str]:
    """按像素宽度折行：中文逐字断，英文/数字连写词不拆。"""
    out: list[str] = []
    for part in text.split("\n"):
        line = ""
        for token in re.findall(r"[A-Za-z0-9_.\-/]+|.", part):
            cand = line + token
            if line and tw(cand, bold) > limit:
                out.append(line.rstrip())
                line = "" if token == " " else token
            else:
                line = cand
        out.append(line.rstrip())
    return out


class Node:
    def __init__(self, key: str, kind: str, lines, w: float | None = None,
                 h: float | None = None):
        self.key = key
        self.kind = kind
        self.lines = [lines] if isinstance(lines, str) else list(lines)
        self.x = self.y = 0.0
        self.w = w or 0.0
        self.h = h or 0.0

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    def measure(self):
        texth = len(self.lines) * LH
        if self.kind in ("start", "end"):
            self.w = self.w or max(240.0, max(tw(l) for l in self.lines) + 76)
            self.h = self.h or (texth + 16)
        elif self.kind == "dec":
            self.w = self.w or max(300.0, max(tw(l) for l in self.lines) + 150)
            self.h = self.h or (texth + 50)
        elif self.kind == "note":
            self.w = self.w or ERR_W
            self.h = self.h or (texth + 24)
        elif self.kind == "err":
            self.w = self.w or max(200.0, max(tw(l) for l in self.lines) + 44)
            self.h = self.h or (texth + 16)
        else:  # proc / state / tag
            self.w = self.w or max(200.0, max(tw(l) for l in self.lines) + 44)
            self.h = self.h or (texth + 22)

    def place(self, cx: float, cy: float):
        self.x, self.y = cx - self.w / 2, cy - self.h / 2


class Edge:
    def __init__(self, pts, label=None, label_at=None, anchor="lm",
                 arrow=True, dashed=False, label_bold=False):
        self.pts = list(pts)
        self.label = label
        self.label_at = label_at
        self.anchor = anchor
        self.arrow = arrow
        self.dashed = dashed
        self.label_bold = label_bold


class Fig:
    def __init__(self, name: str, width: float = W, margin: float = M):
        self.name = name
        self.width = width
        self.margin = margin
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []
        self.height = 0.0

    # ---------------- 构建 ----------------
    def node(self, key, kind, lines, cx=0.0, cy=0.0, w=None, h=None) -> Node:
        n = Node(key, kind, lines, w, h)
        n.measure()
        n.place(cx, cy)
        self.nodes[key] = n
        return n

    def edge(self, pts, **kw):
        e = Edge(pts, **kw)
        self.edges.append(e)
        return e

    # ---------------- 竖向主干 ----------------
    def spine(self, steps, x_spine: float | None = None):
        """steps: list of dict(key,kind,lines,errors=[(lines,label)],down=None,up_label=None)

        errors 里的每项是 (文本, 分支标签)。分支标签只取第一个非空值。
        """
        x_spine = x_spine or (self.margin + SPINE_W / 2)
        x_err = self.margin + SPINE_W + CGAP + ERR_W / 2
        y = self.margin
        rows = []
        for st in steps:
            n = Node(st["key"], st["kind"], st["lines"], SPINE_W if st["kind"] in ("proc", "dec", "note") else None)
            n.measure()
            errs = []
            for i, (lines, _lab) in enumerate(st.get("errors") or []):
                e = Node(f"{st['key']}-e{i}", "err", lines, ERR_W)
                e.measure()
                errs.append(e)
            cluster = sum(e.h for e in errs) + ERR_GAP * max(0, len(errs) - 1)
            band = max(n.h, cluster)
            n.place(x_spine, y + band / 2)
            top = y + (band - cluster) / 2
            for e in errs:
                e.place(x_err, top + e.h / 2)
                top += e.h + ERR_GAP
                self.nodes[e.key] = e
            self.nodes[n.key] = n
            rows.append((n, errs))
            y += band + VGAP
        self.height = y - VGAP + self.margin

        for i, (n, errs) in enumerate(rows):
            if i:
                prev = rows[i - 1][0]
                lab = steps[i].get("up_label")
                e = self.edge([(prev.cx, prev.bottom), (n.cx, n.y)])
                if lab:
                    e.label, e.label_at, e.anchor = lab, (n.cx + 10, (prev.bottom + n.y) / 2), "lm"
            if not errs:
                continue
            label = next((l for _, l in steps[i].get("errors") or [] if l), "否")
            bus_x = n.right + 34
            for j, e in enumerate(errs):
                pts = [(n.right, n.cy), (bus_x, n.cy), (bus_x, e.cy), (e.x, e.cy)]
                if j == 0:
                    self.edge(pts, label=label, label_at=(n.right + 8, n.cy - 16), anchor="lm")
                else:
                    self.edge(pts)

    # ---------------- 绘制 ----------------
    def render(self) -> Image.Image:
        h = self.height or (max(n.bottom for n in self.nodes.values()) + self.margin)
        img = Image.new("RGB", (round(self.width * S), round(h * S)), "white")
        d = ImageDraw.Draw(img)
        f_body = ImageFont.truetype(F_REG, FS * S)
        f_small = ImageFont.truetype(F_REG, FS_SMALL * S)
        f_bold = ImageFont.truetype(F_BOLD, FS * S)

        for e in self.edges:
            self._edge(d, e)
        for n in self.nodes.values():
            self._node(d, n, f_body, f_bold)
        for e in self.edges:
            if e.label:
                self._label(d, e, f_small)
        return img

    @staticmethod
    def _poly(pts):
        return [(p[0] * S, p[1] * S) for p in pts]

    def _edge(self, d: ImageDraw.ImageDraw, e: Edge):
        pts = self._poly(e.pts)
        w = round(2.0 * S)
        if e.dashed:
            for a, b in zip(pts, pts[1:]):
                self._dash(d, a, b, w, 7 * S, 5 * S)
        else:
            d.line(pts, fill=EDGE, width=w, joint="curve")
        if e.arrow and len(pts) >= 2:
            (x0, y0), (x1, y1) = pts[-2], pts[-1]
            dx, dy = x1 - x0, y1 - y0
            L = (dx * dx + dy * dy) ** 0.5 or 1
            ux, uy = dx / L, dy / L
            head, half = 13 * S, 6.2 * S
            bx, by = x1 - ux * head, y1 - uy * head
            d.polygon([(x1, y1), (bx - uy * half, by + ux * half),
                       (bx + uy * half, by - ux * half)], fill=EDGE)

    @staticmethod
    def _dash(d, a, b, w, on, off):
        import math
        ax, ay = a
        bx, by = b
        L = math.hypot(bx - ax, by - ay)
        if not L:
            return
        ux, uy = (bx - ax) / L, (by - ay) / L
        t = 0.0
        while t < L:
            t2 = min(t + on, L)
            d.line([(ax + ux * t, ay + uy * t), (ax + ux * t2, ay + uy * t2)],
                   fill=EDGE, width=w)
            t = t2 + off

    def _node(self, d, n: Node, f_body, f_bold):
        box = [n.x * S, n.y * S, n.right * S, n.bottom * S]
        w = round(2.0 * S)
        k = n.kind
        if k in ("start", "end"):
            fill, stroke = TERM_FILL, TERM_STROKE
            d.rounded_rectangle(box, radius=n.h * S / 2, fill=fill, outline=stroke, width=w)
        elif k == "dec":
            fill, stroke = DEC_FILL, DEC_STROKE
            cx, cy = n.cx * S, n.cy * S
            d.polygon([(cx, n.y * S), (n.right * S, cy), (cx, n.bottom * S), (n.x * S, cy)],
                      fill=fill, outline=stroke, width=w)
        elif k == "err":
            fill, stroke = ERR_FILL, ERR_STROKE
            d.rounded_rectangle(box, radius=10 * S, fill=fill, outline=stroke, width=w)
        elif k == "succ":
            fill, stroke = SUCC_FILL, SUCC_STROKE
            d.rounded_rectangle(box, radius=9 * S, fill=fill, outline=stroke, width=w)
        elif k == "note":
            fill, stroke = NOTE_FILL, NOTE_STROKE
            d.rounded_rectangle(box, radius=8 * S, fill=fill, outline=stroke, width=w)
        elif k == "tag":
            fill, stroke = "#e7eef2", "#5d707b"
            d.rounded_rectangle(box, radius=8 * S, fill=fill, outline=stroke, width=w)
        else:
            fill, stroke = (PROC_FILL, PROC_STROKE) if k == "proc" else ("#f3f7f9", "#5d707b")
            d.rounded_rectangle(box, radius=9 * S, fill=fill, outline=stroke, width=w)
        fnt = f_bold if k in ("start", "end") else f_body
        n_lines = len(n.lines)
        for i, line in enumerate(n.lines):
            y = n.cy + (i - (n_lines - 1) / 2) * LH
            d.text((n.cx * S, y * S), line, font=fnt, fill=INK, anchor="mm")

    def _label(self, d, e: Edge, f_small):
        x, y = e.label_at if e.label_at else e.pts[len(e.pts) // 2]
        fnt = ImageFont.truetype(F_BOLD if e.label_bold else F_REG, FS_SMALL * S)
        w = fnt.getlength(e.label) / S
        h = FS_SMALL
        anchor = e.anchor
        if anchor == "lm":
            x0, y0 = x, y - h / 2
        elif anchor == "rm":
            x0, y0 = x - w, y - h / 2
        else:  # mm
            x0, y0 = x - w / 2, y - h / 2
        d.rectangle([x0 * S - 3, y0 * S - 2, (x0 + w) * S + 3, (y0 + h) * S + 2], fill="white")
        d.text((x0 * S, (y0 + h / 2) * S), e.label, font=fnt, fill=SUB, anchor="lm")

    def save(self, dpi=300):
        img = self.render()
        path = OUT / f"{self.name}.png"
        img.save(path, dpi=(dpi, dpi))
        print(f"{path.name:34s} {img.size[0]:5d}x{img.size[1]:5d}  "
              f"{img.size[1] / img.size[0]:.2f}  (14.4cm 宽 → {14.4 * img.size[1] / img.size[0]:.1f}cm 高)")
        return path


# ================================================================ 图 3-2
def fig32() -> Fig:
    f = Fig("fig3-2-flow-reserve")
    f.spine([
        {"key": "S", "kind": "start", "lines": "客户提交预订"},
        {"key": "V", "kind": "proc", "lines": ["服务端字段校验", "日期・人数・手机号"]},
        {"key": "Q1", "kind": "dec", "lines": "校验通过？",
         "errors": [(["提示字段错误", "回显原表单"], "否")]},
        {"key": "A", "kind": "proc", "lines": ["fn_available_rooms", "预检查可售房"], "up_label": "是"},
        {"key": "Q2", "kind": "dec", "lines": "房间可售？",
         "errors": [(["提示不可售原因", "已订 / 维修 / 重复"], "否")]},
        {"key": "T", "kind": "proc", "lines": ["事务内写 reservation", "状态 pending，来源 online"], "up_label": "是"},
        {"key": "X", "kind": "dec", "lines": "数据库约束校验",
         "errors": [(["23P01 房间已被预订"], "冲突"),
                    (["23514 维修 / 停用区间"], ""),
                    (["23505 请勿重复提交"], "")]},
        {"key": "P", "kind": "proc", "lines": ["触发器展开逐日价格", "回写总额与均价"], "up_label": "通过"},
        {"key": "OK", "kind": "proc", "lines": ["提示预订成功", "等待前台确认"]},
        {"key": "Z", "kind": "end", "lines": "结束"},
    ])
    return f


# ================================================================ 图 3-4
def fig34() -> Fig:
    f = Fig("fig3-4-flow-checkin")
    f.spine([
        {"key": "S", "kind": "start", "lines": "前台检索预订单"},
        {"key": "F", "kind": "dec", "lines": "找到预订？",
         "errors": [(["提示：无此单号或手机号"], "否")]},
        {"key": "S1", "kind": "dec", "lines": "状态已确认？", "up_label": "是",
         "errors": [(["拒绝：当前状态不可入住", "（待确认 / 已入住）"], "否")]},
        {"key": "S2", "kind": "dec", "lines": "入住日已到？", "up_label": "是",
         "errors": [(["拒绝：入住日未到，", "需先改期"], "否")]},
        {"key": "R1", "kind": "dec", "lines": "维修 / 停用？", "up_label": "是",
         "errors": [(["拒绝：请先处理房态"], "是")]},
        {"key": "R2", "kind": "dec", "lines": "清洁中？", "up_label": "否",
         "errors": [(["提示：请先在看板", "标记清洁完成"], "是")]},
        {"key": "G", "kind": "proc", "lines": ["登记入住人与押金", "默认押金 200 元"], "up_label": "否"},
        {"key": "T", "kind": "proc", "lines": ["写 check_in_record、deposit 流水", "订单置 checked_in"]},
        {"key": "U", "kind": "dec", "lines": "唯一约束通过？",
         "errors": [(["拒绝：已有入住记录", "（23505）"], "冲突")]},
        {"key": "OK", "kind": "end", "lines": ["入住成功", "不改 room.status"], "up_label": "通过"},
    ])
    return f


# ================================================================ 图 3-5
def fig35() -> Fig:
    f = Fig("fig3-5-flow-walkin")
    f.spine([
        {"key": "S", "kind": "start", "lines": "前台进入散客入住"},
        {"key": "A", "kind": "proc", "lines": ["选择房间・日期・人数"]},
        {"key": "B", "kind": "dec", "lines": "日期合法？",
         "errors": [(["提示：日期不合法"], "否")]},
        {"key": "C", "kind": "dec", "lines": "房态可用？", "up_label": "是",
         "errors": [(["提示：房间暂不可用", "（维修 / 停用 / 清洁中）"], "否")]},
        {"key": "D", "kind": "proc", "lines": ["fn_available_rooms", "预检查区间可售"], "up_label": "是"},
        {"key": "E", "kind": "dec", "lines": "区间可售？",
         "errors": [(["提示：已被预订或封禁"], "否")]},
        {"key": "F", "kind": "proc", "lines": ["按手机号复用客户档案", "无则新建（无登录账号）"], "up_label": "是"},
        {"key": "G", "kind": "proc", "lines": ["逐日计价・录入押金"]},
        {"key": "H", "kind": "proc", "lines": ["写 reservation", "状态 checked_in，来源 walk_in"]},
        {"key": "I", "kind": "proc", "lines": ["写 check_in_record", "记 deposit 流水"]},
        {"key": "OK", "kind": "end", "lines": "散客入住成功"},
    ])
    return f


# ================================================================ 图 3-6
def fig36() -> Fig:
    f = Fig("fig3-6-flow-extend")
    f.spine([
        {"key": "S", "kind": "start", "lines": "在住订单申请续住"},
        {"key": "Q1", "kind": "dec", "lines": "订单已入住？",
         "errors": [(["拒绝：非在住订单"], "否")]},
        {"key": "Q2", "kind": "dec", "lines": "新离店日更晚？", "up_label": "是",
         "errors": [(["拒绝：日期不合法"], "否")]},
        {"key": "Q3", "kind": "dec", "lines": "与他单重叠？", "up_label": "是",
         "errors": [(["拒绝：房间已被预订"], "是")]},
        {"key": "Q4", "kind": "dec", "lines": "与封禁区间重叠？", "up_label": "否",
         "errors": [(["拒绝：有维修 / 停用"], "是")]},
        {"key": "Q5", "kind": "dec", "lines": "房态可用？", "up_label": "否",
         "errors": [(["拒绝：房态需先恢复"], "否")]},
        {"key": "U", "kind": "proc", "lines": ["事务内更新离店日", "触发器补价格、重算总额"], "up_label": "是"},
        {"key": "OK", "kind": "end", "lines": ["续住成功", "提示新增金额"]},
    ])
    return f


# ================================================================ 图 3-7
def fig37() -> Fig:
    f = Fig("fig3-7-flow-checkout")
    f.spine([
        {"key": "S", "kind": "start", "lines": "打开在住订单结算页"},
        {"key": "A", "kind": "dec", "lines": "已办理退房？",
         "errors": [(["拒绝：不可重复结算"], "是")]},
        {"key": "B", "kind": "proc", "lines": ["按逐日价汇总房费", "累加已登记服务费与本次加收"], "up_label": "否"},
        {"key": "D", "kind": "proc", "lines": ["应收 = 房费 + 服务费 + 加收"]},
        {"key": "E", "kind": "proc", "lines": ["差额 = 应收 − 已收押金"]},
        {"key": "G", "kind": "dec", "lines": "差额为 0？",
         "errors": [(["差额 > 0：提示补收", "并回填表单"], "≠ 0"),
                    (["差额 < 0：提示退款", "并回填表单"], "")]},
        {"key": "H", "kind": "proc", "lines": ["写服务单与收款流水", "单价快照"], "up_label": "是"},
        {"key": "I", "kind": "proc", "lines": ["回写退房时间与三段金额"]},
        {"key": "J", "kind": "proc", "lines": ["订单置 checked_out", "房间置 cleaning"]},
        {"key": "OK", "kind": "end", "lines": ["结算完成", "触发器记房态日志"]},
    ])
    return f


# ================================================================ 图 3-10
def fig310() -> Fig:
    f = Fig("fig3-10-flow-price")
    f.spine([
        {"key": "S", "kind": "start", "lines": "管理员进入房型维护"},
        {"key": "A", "kind": "proc", "lines": ["新建 / 编辑房型", "容量与标准价"]},
        {"key": "B", "kind": "proc", "lines": ["新增价格方案", "起止日期 + 房价"]},
        {"key": "C", "kind": "dec", "lines": "区间重叠？",
         "errors": [(["拒绝：区间重叠"], "是")]},
        {"key": "D", "kind": "proc", "lines": ["写 rate_plan"], "up_label": "否"},
        {"key": "E", "kind": "dec", "lines": "EXCLUDE 校验",
         "errors": [(["回滚并提示区间冲突", "（23P01）"], "冲突")]},
        {"key": "F", "kind": "proc", "lines": ["客户下单逐晚匹配", "未命中取标准价"], "up_label": "通过"},
        {"key": "G", "kind": "proc", "lines": ["触发器写 reservation_price", "逐日价快照"]},
        {"key": "H", "kind": "proc", "lines": ["触发器汇总 total_amount"]},
        {"key": "OK", "kind": "end", "lines": ["后续调价不影响", "已确认订单价格"]},
    ])
    return f


# ================================================================ 图 3-3
def fig33() -> Fig:
    """三个动作各成一条竖向分支：标签 →（判定 → 拒绝）… → 结果状态。

    左侧一条总线从“前台选择动作”分到 ①②③，三条分支互不相交：
    判定框的“拒绝”一律向右接到异常栏，成功一律向下，读图方向单一。
    """
    f = Fig("fig3-3-flow-manage")

    X_TAG, X_SP, X_ERR = 168, 500, 944
    DEC_W, ERR_W2, RES_W = 340, 400, 420

    f.node("S", "start", "预订管理列表：待确认 / 已确认", 584, 48, w=470, h=52)
    f.node("D", "proc", "前台选择动作", 584, 122, w=420, h=58)
    f.edge([(584, 74), (584, 93)])

    def down(y_from, y_to, label):
        f.edge([(X_SP, y_from), (X_SP, y_to)], label=label,
               label_at=(X_SP + 12, (y_from + y_to) / 2), anchor="lm")

    def band(bi, tag, tag_y, checks, res_y, res):
        f.node(f"t{bi}", "tag", tag, X_TAG, tag_y, w=180, h=52)
        for i, (cy, q, rej, rej_lab, down_lab) in enumerate(checks):
            f.node(f"d{bi}{i}", "dec", q, X_SP, cy, w=DEC_W, h=80)
            f.node(f"e{bi}{i}", "err", rej, X_ERR, cy, w=ERR_W2)
            f.edge([(X_SP + DEC_W / 2, cy), (X_ERR - ERR_W2 / 2, cy)], label=rej_lab,
                   label_at=(X_SP + DEC_W / 2 + 10, cy - 16), anchor="lm")
        for i, (cy, *_rest) in enumerate(checks):
            y_to = checks[i + 1][0] - 40 if i + 1 < len(checks) else res_y - 40
            down(cy + 40, y_to, checks[i][-1])
        f.node(f"r{bi}", "succ", res, X_SP, res_y, w=RES_W, h=80)

    band(0, "① 确认", 200,
         [(200, "待确认？", "拒绝：仅待确认可确认", "否", "是")],
         316, ["status = confirmed", "房间占用保持"])
    band(1, "② 取消", 426,
         [(426, "已入住？", "拒绝：请先办理退房", "是", "否"),
          (542, "入住日已过？", "拒绝：请改用未到店", "是", "否")],
         658, ["status = cancelled", "释放房间占用"])
    band(2, "③ 未到店", 768,
         [(768, "已确认？", "拒绝：仅已确认可标记", "否", "是"),
          (884, "入住日已到？", "拒绝：入住日未到", "否", "是")],
         1000, ["status = no_show", "释放房间占用"])

    bus_x = 48
    f.edge([(374, 122), (bus_x, 122), (bus_x, 768)], arrow=False)
    for ty in (200, 426, 768):
        f.edge([(bus_x, ty), (X_TAG - 90, ty)])

    f.height = 1000 + 40 + M
    return f


# ================================================================ 图 3-8
def fig38() -> Fig:
    f = Fig("fig3-8-flow-board")
    f.height = 860
    f.node("A", "proc", "正常 available", 400, 380, w=300, h=76)
    f.node("C", "proc", "清洁中 cleaning", 400, 150, w=300, h=76)
    f.node("M", "proc", "维修中 maintenance", 880, 380, w=330, h=76)
    f.node("D", "proc", "已停用 disabled", 400, 610, w=300, h=76)

    # 正常 ↔ 清洁中
    f.edge([(432, 342), (432, 188)], label="退房结算 / 手动置清洁中", label_at=(450, 265), anchor="lm")
    f.edge([(368, 188), (368, 342)], label="清洁完成", label_at=(350, 265), anchor="rm")
    # 正常 ↔ 维修中
    f.edge([(550, 362), (715, 362)], label="登记维修", label_at=(632, 344), anchor="mm")
    f.edge([(715, 398), (550, 398)], label="结束维修", label_at=(632, 416), anchor="mm")
    # 正常 ↔ 已停用
    f.edge([(432, 418), (432, 572)], label="登记停用", label_at=(450, 495), anchor="lm")
    f.edge([(368, 572), (368, 418)], label="结束停用", label_at=(350, 495), anchor="rm")

    f.node("NOTE", "note", ["登记维修 / 停用前先查区间内有效订单；", "与已有封禁重叠由 EXCLUDE 约束拦截（23P01）"],
           584, 720, w=1100, h=86)
    f.height = 780
    return f


# ================================================================ 图 3-9
def fig39() -> Fig:
    f = Fig("fig3-9-state-reservation")
    f.height = 580
    y = 140
    f.node("P", "proc", "待确认", 110, y, w=150, h=72)
    f.node("C", "proc", "已确认", 390, y, w=150, h=72)
    f.node("I", "proc", "已入住", 670, y, w=150, h=72)
    f.node("O", "proc", "已退房", 950, y, w=150, h=72)
    f.node("X", "proc", "已取消", 390, 410, w=150, h=72)
    f.node("N", "proc", "未到店", 670, 410, w=150, h=72)

    f.edge([(185, y), (315, y)], label="前台确认", label_at=(250, y - 18), anchor="mm")
    f.edge([(465, y), (595, y)], label="办理入住", label_at=(530, y - 18), anchor="mm")
    f.edge([(745, y), (875, y)], label="退房结算", label_at=(810, y - 18), anchor="mm")
    f.edge([(1025, y), (1072, y)])
    f.node("E0", "end", "", 1084, y, w=22, h=22)

    # 待确认 → 已取消
    f.edge([(110, 176), (110, 410), (315, 410)], label="客户 / 前台取消", label_at=(225, 392), anchor="mm")
    # 已确认 → 已取消
    f.edge([(390, 176), (390, 374)], label="入住日前取消", label_at=(374, 248), anchor="rm")
    # 已确认 → 未到店
    f.edge([(450, 176), (450, 300), (670, 300), (670, 374)], label="入住日未到店", label_at=(560, 282), anchor="mm")
    # 终态
    f.edge([(390, 446), (390, 500)])
    f.node("E1", "end", "", 390, 512, w=22, h=22)
    f.edge([(670, 446), (670, 500)])
    f.node("E2", "end", "", 670, 512, w=22, h=22)
    return f


FIGS = [fig32, fig33, fig34, fig35, fig36, fig37, fig38, fig39, fig310]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for make in FIGS:
        make().save()


if __name__ == "__main__":
    main()
