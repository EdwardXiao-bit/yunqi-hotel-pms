# -*- coding: utf-8 -*-
"""重画图 3-1 系统 ER 图：三列链路布局 + 正交走线。

输入：docs/images/report/tables.json（13 表 / 121 列 / 15 外键）
输出：docs/images/report/fig3-1-er.png（宽 1600 px 白底 PNG）

布局原则（这是为了"连线不杂乱"）：
- 三列 = 三条业务链：A 房型→价格→房间→封禁/房态日志；B 预订→逐日价→入住→服务→收款；
  C 账号→客户、服务项目。
- 每个外键要么同列竖线，要么相邻列横线；跨列的长线只走列间走廊，走廊 x 固定不交叉。
- 三条审计外键（created_by / changed_by / operator_user_id）不画线，收在图注里。
"""
from __future__ import annotations

import json
import pathlib

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "docs/images/report/tables.json"
OUT = ROOT / "docs/images/report/fig3-1-er.png"

SCALE = 2
FONT = "C:/Windows/Fonts/msyh.ttc"
FONT_BD = "C:/Windows/Fonts/msyhbd.ttc"

INK = (32, 38, 44)
MUTED = (108, 120, 130)
LINE = (198, 210, 216)
BAND = (237, 243, 245)
FK_C = (20, 92, 118)
PK_C = (138, 74, 18)
EDGE = (118, 132, 142)
WHITE = (255, 255, 255)

CARD_W = 400
HEAD_H = 34
ROW_H = 22
PAD_X = 12
C_HEAD = 12      # 字段名 x
C_TYPE = 158     # 类型 x
C_NOTE = 250     # 说明 x

COL_X = {"A": 76, "B": 596, "C": 1116}
COLUMNS = {
    "A": ["room_type", "rate_plan", "room", "room_block", "room_status_log"],
    "B": ["reservation", "reservation_price", "check_in_record", "service_order", "payment"],
    "C": ["app_user", "customer", "service_item"],
}
# 每张卡的起始 y（手排，让相关行尽量齐平、右列不留大片空白）
TOP_Y = {
    "room_type": 40,
    "rate_plan": 356,
    "room": 660,
    "room_block": 972,
    "room_status_log": 1276,
    "reservation": 40,
    "reservation_price": 470,
    "check_in_record": 682,
    "service_order": 1090,
    "payment": 1348,
    "app_user": 40,
    "customer": 380,
    "service_item": 1340,
}


def font(size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BD if bold else FONT, int(size * SCALE))


def load_tables() -> dict[str, dict]:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    return {t["name"]: t for t in data["tables"]}


def split_rows(table: dict) -> list[tuple[str, str, str, str]]:
    rows = []
    for row in table["rows"]:
        field, ftype, cons, note = (row + ["", "", "", ""])[:4]
        tag = "PK" if "主键" in cons else ("FK" if "外键" in cons else "")
        note = note.split("（")[0].split("(")[0].strip()
        rows.append((field, ftype, tag, note))
    return rows


def layout(tables: dict[str, dict]) -> dict[str, dict]:
    boxes: dict[str, dict] = {}
    for col, names in COLUMNS.items():
        for name in names:
            rows = split_rows(tables[name])
            boxes[name] = {
                "x": COL_X[col],
                "y": TOP_Y[name],
                "w": CARD_W,
                "h": HEAD_H + ROW_H * len(rows) + 10,
                "rows": rows,
            }
    return boxes


def draw_card(d: ImageDraw.ImageDraw, name: str, box: dict, tables: dict) -> None:
    x, y, w, h = (v * SCALE for v in (box["x"], box["y"], box["w"], box["h"]))
    d.rounded_rectangle([x, y, x + w, y + h], radius=6 * SCALE, fill=WHITE,
                        outline=LINE, width=SCALE)
    d.rounded_rectangle([x, y, x + w, y + HEAD_H * SCALE], radius=6 * SCALE,
                        fill=BAND, outline=LINE, width=SCALE)
    d.rectangle([x, y + (HEAD_H - 9) * SCALE, x + w, y + HEAD_H * SCALE], fill=BAND)

    title_cn = tables[name]["title"].replace("表", "")
    bx, by = box["x"], box["y"]
    d.text(((bx + PAD_X) * SCALE, (by + 8) * SCALE), title_cn, font=font(13, True), fill=INK)
    tw = d.textlength(title_cn, font=font(13, True)) / SCALE
    d.text(((bx + PAD_X + tw + 8) * SCALE, (by + 10) * SCALE), name, font=font(10), fill=MUTED)

    ry = by + HEAD_H + 5
    for field, ftype, tag, note in box["rows"]:
        if tag:
            d.text(((bx + C_HEAD) * SCALE, ry * SCALE), tag,
                   font=font(8, True), fill=PK_C if tag == "PK" else FK_C)
        d.text(((bx + C_HEAD + 20) * SCALE, ry * SCALE), field,
               font=font(10.5, tag == "PK"), fill=INK if tag != "FK" else FK_C)
        f_type = font(9.5)
        d.text(((bx + C_TYPE) * SCALE, ry * SCALE),
               clip_text(d, ftype, f_type, C_NOTE - C_TYPE - 6), font=f_type, fill=MUTED)
        f_note = font(9.5)
        d.text(((bx + C_NOTE) * SCALE, ry * SCALE),
               clip_text(d, note, f_note, CARD_W - C_NOTE - 14), font=f_note, fill=MUTED)
        ry += ROW_H



def clip_text(d: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont, max_w: float) -> str:
    """按像素宽度裁剪，超出加省略号。"""
    if d.textlength(text, font=f) / SCALE <= max_w:
        return text
    out = text
    while out and d.textlength(out + "…", font=f) / SCALE > max_w:
        out = out[:-1]
    return out + "…"


def polyline(d: ImageDraw.ImageDraw, pts: list[tuple[int, int]]) -> None:
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        d.line([x1 * SCALE, y1 * SCALE, x2 * SCALE, y2 * SCALE], fill=EDGE, width=SCALE)


def arrow(d: ImageDraw.ImageDraw, at: tuple[int, int], direction: str) -> None:
    x, y = at[0] * SCALE, at[1] * SCALE
    s = 5 * SCALE
    if direction == "right":
        d.polygon([(x, y), (x - s, y - s * 0.6), (x - s, y + s * 0.6)], fill=EDGE)
    elif direction == "left":
        d.polygon([(x, y), (x + s, y - s * 0.6), (x + s, y + s * 0.6)], fill=EDGE)
    elif direction == "down":
        d.polygon([(x, y), (x - s * 0.6, y - s), (x + s * 0.6, y - s)], fill=EDGE)
    else:
        d.polygon([(x, y), (x - s * 0.6, y + s), (x + s * 0.6, y + s)], fill=EDGE)


def overlaps(boxes: dict[str, dict], x: int, y: int, w: int, h: int) -> bool:
    for b in boxes.values():
        if x < b["x"] + b["w"] and x + w > b["x"] and y < b["y"] + b["h"] and y + h > b["y"]:
            return True
    return False


def label(d: ImageDraw.ImageDraw, boxes: dict[str, dict], pts: list[tuple[int, int]],
          text: str) -> None:
    """在最长且不压卡片的线段旁放标签。"""
    f = font(9.5, True)
    tw = int(d.textlength(text, font=f) / SCALE) + 4
    segs = [s for s in zip(pts, pts[1:])
            if abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]) >= 90]
    segs.sort(key=lambda s: -(abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1])))
    for (x1, y1), (x2, y2) in segs:
        mx, my = (x1 + x2) // 2, (y1 + y2) // 2
        if y1 == y2:          # 横线：标签压线上方
            lx, ly = mx - tw // 2, my - 14
        else:                 # 竖线：标签放线右侧
            lx, ly = mx + 5, my - 8
        if not overlaps(boxes, lx - 2, ly - 1, tw + 4, 15):
            d.rectangle([lx * SCALE, ly * SCALE, (lx + tw) * SCALE, (ly + 13) * SCALE],
                        fill=WHITE)
            d.text((lx * SCALE, ly * SCALE), text, font=f, fill=EDGE)
            return


def main() -> None:
    tables = load_tables()
    boxes = layout(tables)

    def row_y(name: str, field: str) -> int:
        b = boxes[name]
        for i, (f, *_r) in enumerate(b["rows"]):
            if f == field:
                return b["y"] + HEAD_H + 5 + i * ROW_H + 7
        raise KeyError(f"{name}.{field}")

    def right(n: str) -> int:
        return boxes[n]["x"] + boxes[n]["w"]

    def bottom(n: str) -> int:
        return boxes[n]["y"] + boxes[n]["h"]

    edges: list[tuple[list[tuple[int, int]], str, str]] = []

    def enter_left(n: str, field: str, lane: int) -> list[tuple[int, int]]:
        """从卡片右缘出发，走右侧走廊 lane，回到卡片右缘同一行（向左指）。"""
        y = row_y(n, field)
        return [(right(n), y), (lane, y)]

    def from_left(n: str, field: str, lane: int) -> list[tuple[int, int]]:
        """从卡片左缘出发走到左侧走廊 lane。"""
        y = row_y(n, field)
        return [(boxes[n]["x"], y), (lane, y)]

    # ① 房型 → 价格方案（A 列内竖向，两卡之间）
    edges.append(([(276, bottom("room_type")), (276, boxes["rate_plan"]["y"])], "1:N", "down"))
    # ② 房型 → 房间：左侧走廊 16（避开价格方案卡）
    edges.append(([(boxes["room_type"]["x"], row_y("room_type", "id")),
                   (14, row_y("room_type", "id")),
                   (14, row_y("room", "room_type_id")),
                   (boxes["room"]["x"], row_y("room", "room_type_id"))], "1:N", "right"))
    # ③ 房间 → 维修停用区间：左侧走廊 26 → 封禁卡左缘
    edges.append(([(boxes["room"]["x"], row_y("room", "remark")),
                   (36, row_y("room", "remark")),
                   (36, row_y("room_block", "room_id")),
                   (boxes["room_block"]["x"], row_y("room_block", "room_id"))], "1:N", "right"))
    # ④ 房间 → 房态变更日志：左侧走廊 34
    edges.append(([(boxes["room"]["x"], row_y("room", "created_at")),
                   (58, row_y("room", "created_at")),
                   (58, row_y("room_status_log", "room_id")),
                   (boxes["room_status_log"]["x"], row_y("room_status_log", "room_id"))], "1:N", "right"))
    # ⑤ 房间 → 预订：右侧走廊 500（A 列进 B 列）
    edges.append(([(right("room"), row_y("room", "id")),
                   (500, row_y("room", "id")),
                   (500, row_y("reservation", "room_id")),
                   (boxes["reservation"]["x"], row_y("reservation", "room_id"))], "1:N", "right"))

    # ⑥ 预订 → 逐日成交价格（B 列内竖向，两卡之间）
    edges.append(([(760, bottom("reservation")), (760, boxes["reservation_price"]["y"])],
                  "1:N", "down"))
    # ⑦ 入住记录 → 增值服务明细（B 列内竖向，两卡之间）
    edges.append(([(760, bottom("check_in_record")), (760, boxes["service_order"]["y"])],
                  "1:N", "down"))
    # ⑧ 预订 → 入住记录：走廊 1012（避开逐日价格卡，且在 B 列右缘 996 之外）
    edges.append(([(right("reservation"), row_y("reservation", "updated_at")),
                   (1034, row_y("reservation", "updated_at")),
                   (1034, row_y("check_in_record", "reservation_id")),
                   (right("check_in_record"), row_y("check_in_record", "reservation_id"))],
                  "1:1", "left"))
    # ⑨ 入住记录 → 支付退款流水：走廊 1032
    edges.append(([(right("check_in_record"), row_y("check_in_record", "id")),
                   (1056, row_y("check_in_record", "id")),
                   (1056, row_y("payment", "check_in_record_id")),
                   (right("payment"), row_y("payment", "check_in_record_id"))], "1:N", "left"))
    # ⑩ 账号 → 客户（C 列内竖向）
    edges.append(([(1286, bottom("app_user")), (1286, boxes["customer"]["y"])], "1:1", "down"))
    # ⑪ 客户 → 预订：走廊 1052
    edges.append(([(boxes["customer"]["x"], row_y("customer", "id")),
                   (1012, row_y("customer", "id")),
                   (1012, row_y("reservation", "customer_id")),
                   (right("reservation"), row_y("reservation", "customer_id"))], "1:N", "left"))
    # ⑫ 增值服务项目 → 服务明细：走廊 1072
    edges.append(([(boxes["service_item"]["x"], row_y("service_item", "id")),
                   (1078, row_y("service_item", "id")),
                   (1078, row_y("service_order", "service_item_id")),
                   (right("service_order"), row_y("service_order", "service_item_id"))], "1:N", "left"))

    width = max(right(n) for n in boxes) + 40
    height = max(bottom(n) for n in boxes) + 74
    img = Image.new("RGB", (width * SCALE, height * SCALE), WHITE)
    d = ImageDraw.Draw(img)

    for pts, text, tail in edges:
        polyline(d, pts)
        arrow(d, pts[-1], tail)
        label(d, boxes, pts, text)

    for name, box in boxes.items():
        draw_card(d, name, box, tables)

    note = ("审计外键（未画线，避免交叉）：room_block.created_by、room_status_log.changed_by、"
            "payment.operator_user_id → app_user(id)")
    d.text((40 * SCALE, (height - 42) * SCALE), note, font=font(11), fill=MUTED)

    img = img.resize((1600, int(img.height * 1600 / img.width)), Image.LANCZOS)
    img.save(OUT)
    print(f"已生成 {OUT.relative_to(ROOT)}（{img.width}×{img.height}）")


if __name__ == "__main__":
    main()
