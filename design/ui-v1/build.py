#!/usr/bin/env python3
"""Generate the FigCraft script for the ui-v1 proposal (release 1: shared foundation, desktop 1440x900).

Usage (from design/ui-v1):
    python3 build.py /tmp/ui-v1.json
    figcraft-cli run /tmp/ui-v1.json --out ui-v1.figcraft
    figcraft-cli export ui-v1.figcraft --out screens --scale 1

Layer ids are assumed to follow creation order starting at 2, so the script only works on a new document.
Chart data in the screens is synthetic (fixed seed), not real prices.
"""
import json
import random
import sys

TH, EN = "Noto Sans Thai", "Inter"
W, H = 1440, 900

DARK = dict(
    bg="#0E1116", card="#161B22", surface="#1D232C", line="#2A323D", fg="#E8ECF1", muted="#97A1AF", faint="#6B7685",
    accent="#7C9CFF", onAccent="#0E1116", accentSoft="#1B2440",
    good="#4CC38A", goodSoft="#12281F", bad="#F0717B", badSoft="#2E1B1F", hint="#D8B25A", hintSoft="#2B2414",
    up="#2FB6A0", down="#E5646E", grid="#1C222B", ma1="#D8B25A", ma2="#7C9CFF", draw="#C792EA",
)
LIGHT = dict(
    bg="#F7F8FA", card="#FFFFFF", surface="#F0F2F5", line="#D9DEE5", fg="#151A21", muted="#5B6573", faint="#8A94A3",
    accent="#3557D6", onAccent="#FFFFFF", accentSoft="#E6ECFF",
    good="#1F8A5B", goodSoft="#E3F4EC", bad="#C8323F", badSoft="#FBE6E8", hint="#8A6A12", hintSoft="#F6EEDA",
    up="#12867A", down="#C8323F", grid="#EDF0F4", ma1="#8A6A12", ma2="#3557D6", draw="#7B3FB5",
)

steps = []
_next = [2]


def _add(cmd, params):
    steps.append({"command": cmd, "params": params})
    i = _next[0]
    _next[0] += 1
    return i


def frame(parent, name, w=None, h=None, x=0, y=0, **props):
    p = {"name": name, "x": x, "y": y, "select": False}
    if w is not None:
        p["width"] = w
    if h is not None:
        p["height"] = h
    if parent is not None:
        p["parent"] = parent
    if props:
        p["props"] = props
    return _add("frame.create", p)


def text(parent, s, size=14, color="#fff", font=TH, style="Regular", x=0, y=0, **props):
    pr = {"fontFamily": font, "fontStyle": style, "fontSize": size, "fill": color}
    pr.update(props)
    p = {"text": s, "x": x, "y": y, "props": pr, "select": False}
    if parent is not None:
        p["parent"] = parent
    return _add("text.create", p)


def vector(parent, path, name, stroke=None, fill=None, weight=1, **props):
    pr = {"fill": fill or "none", "stroke": stroke or "none", "strokeWeight": weight}
    pr.update(props)
    return _add("vector.create", {"path": path, "x": 0, "y": 0, "parent": parent, "name": name, "props": pr, "select": False})


def col(parent, name, gap=0, pad=0, **props):
    base = dict(layout="vertical", gap=gap, padding=pad, sizingH="fill", sizingV="hug", fill="none")
    base.update(props)
    return frame(parent, name, **base)


def row(parent, name, gap=0, pad=0, **props):
    base = dict(layout="horizontal", gap=gap, padding=pad, sizingH="fill", sizingV="hug", fill="none", crossAlign="center")
    base.update(props)
    return frame(parent, name, **base)


def button(parent, label, c, kind="primary", fill_w=False, size=15):
    fill = {"primary": c["accent"], "secondary": "none", "quiet": c["surface"], "up": c["up"], "down": c["down"]}[kind]
    color = {"primary": c["onAccent"], "secondary": c["fg"], "quiet": c["fg"], "up": c["bg"], "down": c["bg"]}[kind]
    props = dict(layout="horizontal", mainAlign="center", crossAlign="center", padding=[12, 20, 12, 20],
                 sizingH="fill" if fill_w else "hug", sizingV="hug", cornerRadius=12, fill=fill)
    if kind == "secondary":
        props.update(stroke=c["line"], strokeWeight=1)
    b = frame(parent, f"Button / {label}", **props)
    text(b, label, size, color, TH, "SemiBold")
    return b


def pill(parent, label, fg, bg, font=TH):
    p = frame(parent, f"Pill / {label}", layout="horizontal", padding=[4, 10, 4, 10], sizingH="hug", sizingV="hug",
              cornerRadius=999, fill=bg, crossAlign="center")
    text(p, label, 13, fg, font, "Medium")
    return p


def bar(parent, c, frac, width, color=None, h=8, stretch=False):
    """A progress bar. stretch: the track fills its auto layout parent and `width` is only what the fill is measured against."""
    extra = dict(layout="horizontal", sizingH="fill", sizingV="fixed") if stretch else {}
    t = frame(parent, "Progress track", w=width, h=h, fill=c["surface"], cornerRadius=h / 2, clip=True, **extra)
    if frac > 0:
        frame(t, "Progress fill", w=max(h, int(width * frac)), h=h, fill=color or c["accent"], cornerRadius=h / 2)
    return t


# ---------------------------------------------------------------- chart
def series(n, seed, start=100.0, drift=0.0006, vol=0.018):
    rnd = random.Random(seed)
    out, px = [], start
    for _ in range(n):
        o = px * (1 + rnd.gauss(0, vol / 3))
        cl = o * (1 + rnd.gauss(drift, vol))
        hi = max(o, cl) * (1 + abs(rnd.gauss(0, vol / 2)))
        lo = min(o, cl) * (1 - abs(rnd.gauss(0, vol / 2)))
        out.append((o, hi, lo, cl, rnd.uniform(0.4, 1.0) * (1.6 if abs(cl - o) / o > vol else 1.0)))
        px = cl
    return out


def sma(vals, k):
    return [None if i < k - 1 else sum(vals[i - k + 1:i + 1]) / k for i in range(len(vals))]


def chart(parent, c, w, h, data, name="Chart", ma=(), hlines=(), trend=None, volume=True, hidden_from=None, labels=True):
    """Candles on a plain frame. hlines: [(price, colour, label)], trend: (i0, p0, i1, p1), hidden_from: first bar not yet revealed."""
    f = frame(parent, name, w, h, fill=c["card"], clip=True, cornerRadius=0)
    axis_w = (96 if hlines else 64) if labels else 0
    vol_h = int(h * 0.16) if volume else 0
    pw, ph = w - axis_w - 16, h - vol_h - 40
    top = 16
    shown = data if hidden_from is None else data[:hidden_from]
    lo = min(d[2] for d in shown) * 0.985
    hi = max(d[1] for d in shown) * 1.015
    n = len(data)
    step = pw / n
    bw = max(2.0, step * 0.62)

    def X(i):
        return 8 + step * (i + 0.5)

    def Y(p):
        return top + (hi - p) / (hi - lo) * ph

    grid = "".join(f"M0 {top + ph * k / 5:.1f}H{w - axis_w}" for k in range(6))
    vector(f, grid, "Grid", stroke=c["grid"])
    if labels:
        for k in range(6):
            p = hi - (hi - lo) * k / 5
            text(f, f"{p:,.2f}", 12, c["muted"], EN, "Regular", x=w - axis_w + 8, y=top + ph * k / 5 - 8)
    for sign, colour in ((1, c["up"]), (-1, c["down"])):
        wick, body, vol = "", "", ""
        for i, (o, hh, ll, cl, v) in enumerate(shown):
            if (cl >= o) != (sign > 0):
                continue
            x = X(i)
            wick += f"M{x:.1f} {Y(hh):.1f}V{Y(ll):.1f}"
            y0, y1 = Y(max(o, cl)), Y(min(o, cl))
            body += f"M{x - bw / 2:.1f} {y0:.1f}h{bw:.1f}v{max(1.0, y1 - y0):.1f}h{-bw:.1f}z"
            if volume:
                vh = min(v, 1.0) * vol_h * 0.9
                vol += f"M{x - bw / 2:.1f} {h - 8 - vh:.1f}h{bw:.1f}v{vh:.1f}h{-bw:.1f}z"
        if wick:
            vector(f, wick, "Wicks", stroke=colour)
            vector(f, body, "Bodies", fill=colour)
        if vol:
            vector(f, vol, "Volume", fill=colour, opacity=0.45)
    closes = [d[3] for d in shown]
    for k, colour in ma:
        pts = [(X(i), Y(v)) for i, v in enumerate(sma(closes, k)) if v is not None]
        if len(pts) > 1:
            vector(f, "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts), f"SMA {k}", stroke=colour, weight=1.5)
    for price, colour, label in hlines:
        y = Y(price)
        vector(f, f"M0 {y:.1f}H{w - axis_w}", f"Line {label}", stroke=colour, weight=1.5, dashes=[6, 4])
        if labels:
            tag = frame(f, f"Tag {label}", x=w - axis_w, y=y - 11, layout="horizontal", padding=[2, 6, 2, 6], sizingH="hug",
                        sizingV="hug", fill=colour, cornerRadius=4)
            text(tag, label, 12, c["bg"], TH, "Medium")
    if trend:
        i0, p0, i1, p1 = trend
        vector(f, f"M{X(i0):.1f} {Y(p0):.1f}L{X(i1):.1f} {Y(p1):.1f}", "Trend line", stroke=c["draw"], weight=2)
        for i, p in ((i0, p0), (i1, p1)):
            frame(f, "Handle", 10, 10, x=X(i) - 5, y=Y(p) - 5, fill=c["card"], stroke=c["draw"], strokeWeight=2, cornerRadius=5)
    if hidden_from is not None:
        x = X(hidden_from) - step / 2
        frame(f, "Not revealed", w - axis_w - x, h, x=x, y=0, fill=c["bg"], opacity=0.55)
        text(f, "ยังไม่เปิด", 13, c["muted"], TH, "Medium", x=x + 16, y=top + 8)
    return f


# ---------------------------------------------------------------- shell
NAV = ["วันนี้", "Road map", "ห้องกราฟ", "ห้องฝึกเทรด", "พจนานุกรม", "ความคืบหน้า"]
YOFF = [0]


def screen(name, x, c, label):
    y = YOFF[0]
    text(None, label, 16, "#8A94A3", TH, "Medium", x=x, y=y - 40)
    return frame(None, name, W, H, x, y, fill=c["bg"], layout="horizontal", padding=0, gap=0, clip=True)


def sidebar(s, c, active):
    sb = frame(s, "Sidebar", w=232, layout="vertical", sizingH="fixed", sizingV="fill", padding=[24, 16, 24, 16], gap=24,
               fill=c["card"], stroke=c["line"], strokeWeight=1, strokeSides=[0, 1, 0, 0])
    brand = col(sb, "Brand", gap=2, pad=[0, 8, 0, 8])
    text(brand, "Zero to Hero", 18, c["fg"], EN, "Bold")
    text(brand, "เรียนเทรดจากศูนย์", 13, c["muted"])
    nav = col(sb, "Nav", gap=4)
    for item in NAV:
        on = item == active
        r = row(nav, f"Nav / {item}", gap=12, pad=[10, 12, 10, 12], cornerRadius=12, fill=c["accentSoft"] if on else "none")
        frame(r, "Dot", 8, 8, fill=c["accent"] if on else c["faint"], cornerRadius=4, sizingH="fixed", sizingV="fixed")
        text(r, item, 15, c["accent"] if on else c["fg"], TH if item != "Road map" else EN, "SemiBold" if on else "Regular")
    frame(sb, "Spacer", sizingH="fill", sizingV="fill", fill="none", layout="vertical")
    foot = col(sb, "Streak", gap=2, pad=12, fill=c["surface"], cornerRadius=12)
    text(foot, "เรียนต่อเนื่อง", 13, c["muted"])
    text(foot, "12 วัน", 18, c["fg"], TH, "Bold")
    return sb


def main_area(s, c, pad=40, gap=24):
    return frame(s, "Main", layout="vertical", sizingH="fill", sizingV="fill", padding=pad, gap=gap, fill="none")


def card(parent, c, name, gap=16, pad=24, **props):
    base = dict(fill=c["card"], cornerRadius=20)
    base.update(props)
    return col(parent, name, gap=gap, pad=pad, **base)


# ---------------------------------------------------------------- screens
def home(x, c, label):
    s = screen("Home", x, c, label)
    sidebar(s, c, "วันนี้")
    m = main_area(s, c)
    head = col(m, "Head", gap=4)
    text(head, "วันนี้", 28, c["fg"], TH, "Bold")
    text(head, "วันศุกร์ที่ 18 ธันวาคม · เรียนวันละบท 15–20 นาที", 15, c["muted"])
    body = row(m, "Body", gap=24, crossAlign="min", sizingV="fill")
    left = col(body, "Left", gap=24)
    today = card(left, c, "Today card", gap=20, pad=28)
    top = row(today, "Top", gap=12)
    pill(top, "ร2 อ่านกราฟ", c["accent"], c["accentSoft"])
    text(top, "บทที่ 9 จาก 24", 14, c["muted"])
    tt = col(today, "Title", gap=6)
    text(tt, "ตีเส้นแนวนอนด้วยตัวเอง", 26, c["fg"], TH, "Bold")
    text(tt, "จบบทนี้แล้วคุณจะใช้เครื่องมือตีเส้นแนวรับแนวต้านบนกราฟได้", 16, c["muted"], sizingH="fill", textAutoResize="height")
    chart(today, c, 800, 220, series(70, 7), "Preview chart", hlines=[(103.5, c["draw"], "แนวรับ")], volume=False, labels=False)
    act = row(today, "Actions", gap=16)
    button(act, "เริ่มบทเรียน", c)
    text(act, "ประมาณ 18 นาที · แบบฝึกหัด 7 ข้อ", 14, c["muted"])
    rev = card(left, c, "Review card", gap=12, pad=24)
    rr = row(rev, "Row", gap=16, mainAlign="spaceBetween")
    rl = col(rr, "Text", gap=4)
    text(rl, "ทบทวนจุดอ่อน", 18, c["fg"], TH, "SemiBold")
    text(rl, "3 หัวข้อถึงกำหนดวันนี้: ไส้เทียน, ช่วงเวลาของกราฟ, ส่วนต่างราคา", 15, c["muted"])
    button(rr, "ทบทวน 5 นาที", c, "secondary")

    right = frame(body, "Right", w=360, layout="vertical", sizingH="fixed", sizingV="hug", gap=24, fill="none")
    prog = card(right, c, "Foundation progress", gap=16)
    text(prog, "พื้นฐานร่วม", 18, c["fg"], TH, "SemiBold")
    for code, title, done, total in [("ร1", "พื้นฐานการลงทุน", 14, 14), ("ร2", "อ่านกราฟ", 8, 24), ("ร3", "เครื่องมือช่วยเทรด", 0, 22),
                                     ("ร4", "แผนเทรดและคุมความเสี่ยง", 0, 12)]:
        it = col(prog, f"Module {code}", gap=6)
        r = row(it, "Label", mainAlign="spaceBetween")
        text(r, f"{code}  {title}", 14, c["fg"] if done else c["muted"])
        text(r, f"{done}/{total}", 13, c["muted"], EN)
        bar(it, c, done / total, 312, c["good"] if done == total else c["accent"])
    plan = card(right, c, "Next unlock", gap=8)
    text(plan, "เปิดแล้วจากการผ่าน ร1", 14, c["muted"])
    text(plan, "ส่วน \"รู้จัก\" ของทุกเส้นทาง", 16, c["fg"], TH, "SemiBold")
    text(plan, "เส้นทางจะเปิดให้เรียนในรุ่นถัดไป", 14, c["muted"])


def roadmap(x, c, label):
    s = screen("Road map", x, c, label)
    sidebar(s, c, "Road map")
    m = main_area(s, c, gap=28)
    head = col(m, "Head", gap=4)
    text(head, "Road map", 28, c["fg"], EN, "Bold")
    text(head, "ทุกคนเรียนพื้นฐานร่วมก่อน แล้วเลือกเส้นทางที่สนใจ", 15, c["muted"])
    sec = col(m, "Foundation", gap=12)
    text(sec, "พื้นฐานร่วม", 16, c["muted"], TH, "SemiBold")
    r = row(sec, "Modules", gap=12, crossAlign="min")
    mods = [("ร1", "พื้นฐานการลงทุน", "ชั้นแรก", "จบแล้ว", 1.0), ("ร2", "อ่านกราฟ", "ชั้นสอง", "กำลังเรียน 8/24", 8 / 24),
            ("ร3", "เครื่องมือช่วยเทรด", "ชั้นสอง", "ล็อก: ผ่าน ร2 ก่อน", 0), ("ร4", "แผนเทรดและคุมความเสี่ยง", "ชั้นสอง", "ล็อก: ผ่าน ร3 ก่อน", 0)]
    for code, title, tier, state, frac in mods:
        locked = state.startswith("ล็อก")
        cur = state.startswith("กำลัง")
        cd = card(r, c, f"Module {code}", gap=12, pad=20, stroke=c["accent"] if cur else c["line"], strokeWeight=2 if cur else 1)
        t = row(cd, "Top", mainAlign="spaceBetween")
        text(t, code, 22, c["faint"] if locked else c["fg"], TH, "Bold")
        pill(t, tier, c["muted"], c["surface"])
        text(cd, title, 16, c["faint"] if locked else c["fg"], TH, "SemiBold", sizingH="fill", textAutoResize="height")
        bar(cd, c, frac, 224, c["good"] if frac == 1 else c["accent"])
        text(cd, state, 13, c["good"] if frac == 1 else (c["accent"] if cur else c["faint"]))
    sec2 = col(m, "Tracks", gap=12)
    text(sec2, "เส้นทาง · เลือกตามความสนใจ", 16, c["muted"], TH, "SemiBold")
    tracks = [("หุ้น", "งบการเงิน · วิเคราะห์หุ้น · Swing"), ("ทองคำ", "ทองในไทย · ราคาทองโลก"), ("ค่าเงิน", "คู่เงิน · เลเวอเรจ"),
              ("ฟิวเจอร์ส", "สัญญา · เงินประกัน"), ("ออปชัน", "Call และ Put · กลยุทธ์"), ("คริปโต", "เหรียญ · กระดานเทรด"),
              ("MT5", "ใช้งาน · ทดสอบย้อนหลัง · EA"), ("Day trade", "กราฟรายนาที"), ("บอทเทรด", "เขียนกติกาเป็นโค้ด")]
    for i in range(0, 9, 5):
        rr = row(sec2, f"Track row {i}", gap=12, crossAlign="min")
        for name, sub in tracks[i:i + 5]:
            cd = card(rr, c, f"Track {name}", gap=8, pad=16, cornerRadius=16)
            text(cd, name, 16, c["fg"], TH if name not in ("MT5", "Day trade") else EN, "SemiBold")
            text(cd, sub, 13, c["muted"], sizingH="fill", textAutoResize="height")
            pill(cd, "ยังไม่เปิดในรุ่นนี้", c["faint"], c["surface"])
        if i == 5:
            frame(rr, "Filler", sizingH="fill", sizingV="hug", fill="none", layout="vertical")


def lesson(x, c, label):
    s = screen("Lesson player / draw", x, c, label)
    wrap = frame(s, "Player", layout="vertical", sizingH="fill", sizingV="fill", fill="none")
    top = row(wrap, "Top bar", gap=20, pad=[16, 32, 16, 32])
    text(top, "×", 26, c["muted"], EN)
    bar(top, c, 4 / 7, 1180, stretch=True)
    text(top, "ร2-09 · ข้อ 4 จาก 7", 14, c["muted"])
    body = row(wrap, "Body", gap=24, pad=[8, 32, 24, 32], crossAlign="min", sizingV="fill")
    left = frame(body, "Task", w=380, layout="vertical", sizingH="fixed", sizingV="hug", gap=16, fill="none")
    pill(left, "ตีเส้นเอง", c["accent"], c["accentSoft"])
    text(left, "ตีเส้นแนวรับของกราฟนี้", 24, c["fg"], TH, "Bold", sizingH="fill", textAutoResize="height")
    text(left, "เลือกเครื่องมือเส้นแนวนอนจากแถบด้านซ้ายของกราฟ แล้ววางเส้นที่ระดับราคาที่ราคาลงมาแล้วเด้งกลับอย่างน้อยสองครั้ง",
         16, c["muted"], sizingH="fill", textAutoResize="height", lineHeight="160%")
    tip = col(left, "Hint", gap=4, pad=16, fill=c["hintSoft"], cornerRadius=12)
    text(tip, "คำใบ้", 14, c["hint"], TH, "SemiBold")
    text(tip, "มองหาจุดต่ำที่อยู่ระดับใกล้กัน ไม่จำเป็นต้องตรงกันพอดี", 15, c["fg"], sizingH="fill", textAutoResize="height")
    gl = row(left, "Glossary link", gap=8)
    text(gl, "แนวรับ (Support)", 15, c["accent"], TH, "Medium", textDecoration="underline")
    text(gl, "กดดูความหมาย", 13, c["muted"])

    right = col(body, "Chart area", gap=0, fill=c["card"], cornerRadius=20, clip=True, sizingV="fill")
    bar_ = row(right, "Chart header", gap=12, pad=[12, 16, 12, 16], stroke=c["line"], strokeWeight=1, strokeSides=[0, 0, 1, 0])
    text(bar_, "KO · รายวัน", 15, c["fg"], EN, "SemiBold")
    pill(bar_, "ข้อมูลที่บันทึกไว้", c["muted"], c["surface"])
    inner = row(right, "Chart row", gap=0, crossAlign="min", sizingV="fill")
    tools = frame(inner, "Draw tools", w=52, layout="vertical", sizingH="fixed", sizingV="fill", padding=8, gap=8, fill=c["card"],
                  stroke=c["line"], strokeWeight=1, strokeSides=[0, 1, 0, 0])
    for i, t in enumerate(["╱", "―", "▱", "Fib", "T", "⌫"]):
        b = frame(tools, f"Tool {t}", 36, 36, layout="horizontal", mainAlign="center", crossAlign="center", cornerRadius=12,
                  fill=c["accentSoft"] if i == 1 else "none", sizingH="fixed", sizingV="fixed")
        text(b, t, 13 if t == "Fib" else 16, c["accent"] if i == 1 else c["muted"], EN, "Medium")
    chart(inner, c, 920, 662, series(90, 21, 58.0, 0.0002, 0.012), "Exercise chart", hlines=[(56.2, c["draw"], "เส้นของคุณ")])
    bottom = row(wrap, "Bottom bar", gap=16, pad=[16, 32, 16, 32], mainAlign="spaceBetween", fill=c["card"], stroke=c["line"],
                 strokeWeight=1, strokeSides=[1, 0, 0, 0])
    text(bottom, "วางเส้นแล้ว 1 เส้น · ลากเพื่อปรับ", 15, c["muted"])
    button(bottom, "ตรวจคำตอบ", c)


def lesson_result(x, c, label):
    s = screen("Lesson player / result", x, c, label)
    wrap = frame(s, "Player", layout="vertical", sizingH="fill", sizingV="fill", fill="none")
    top = row(wrap, "Top bar", gap=20, pad=[16, 32, 16, 32])
    text(top, "×", 26, c["muted"], EN)
    bar(top, c, 4 / 7, 1180, stretch=True)
    text(top, "ร2-09 · ข้อ 4 จาก 7", 14, c["muted"])
    body = row(wrap, "Body", gap=24, pad=[8, 32, 24, 32], crossAlign="min", sizingV="fill")
    left = frame(body, "Task", w=380, layout="vertical", sizingH="fixed", sizingV="hug", gap=16, fill="none")
    pill(left, "ตีเส้นเอง", c["accent"], c["accentSoft"])
    text(left, "ตีเส้นแนวรับของกราฟนี้", 24, c["fg"], TH, "Bold", sizingH="fill", textAutoResize="height")
    why = col(left, "Why", gap=8, pad=16, fill=c["surface"], cornerRadius=12)
    text(why, "ทำไมเส้นนี้ถูก", 14, c["muted"], TH, "SemiBold")
    text(why, "ราคาลงมาแตะบริเวณ 56 แล้วเด้งกลับสามครั้ง เส้นของคุณอยู่ห่างจากเส้นเฉลย 0.8% ซึ่งอยู่ในระยะที่ยอมรับ", 15, c["fg"],
         sizingH="fill", textAutoResize="height", lineHeight="160%")
    text(left, "เส้นแนวรับเป็นบริเวณ ไม่ใช่ราคาเดียว สองคนตีต่างกันเล็กน้อยก็ถูกทั้งคู่ได้", 15, c["muted"], sizingH="fill",
         textAutoResize="height", lineHeight="160%")
    right = col(body, "Chart area", gap=0, fill=c["card"], cornerRadius=20, clip=True, sizingV="fill")
    bar_ = row(right, "Chart header", gap=12, pad=[12, 16, 12, 16], stroke=c["line"], strokeWeight=1, strokeSides=[0, 0, 1, 0])
    text(bar_, "KO · รายวัน", 15, c["fg"], EN, "SemiBold")
    pill(bar_, "เส้นของคุณ", c["bg"], c["draw"])
    pill(bar_, "เส้นเฉลย", c["bg"], c["good"])
    chart(right, c, 972, 662, series(90, 21, 58.0, 0.0002, 0.012), "Result chart",
          hlines=[(56.2, c["draw"], "ของคุณ"), (55.75, c["good"], "เฉลย")])
    bottom = row(wrap, "Result bar", gap=16, pad=[16, 32, 16, 32], mainAlign="spaceBetween", fill=c["goodSoft"], stroke=c["good"],
                 strokeWeight=2, strokeSides=[1, 0, 0, 0])
    rl = row(bottom, "Verdict", gap=12, sizingH="hug")
    ok = frame(rl, "Check", 36, 36, layout="horizontal", mainAlign="center", crossAlign="center", cornerRadius=18, fill=c["good"],
               sizingH="fixed", sizingV="fixed")
    text(ok, "✓", 20, c["bg"], EN, "Bold")
    text(rl, "ถูกต้อง", 20, c["good"], TH, "Bold")
    button(bottom, "ถัดไป", c)


def replay(x, c, label):
    s = screen("Replay room", x, c, label)
    sidebar(s, c, "ห้องฝึกเทรด")
    m = frame(s, "Main", layout="vertical", sizingH="fill", sizingV="fill", padding=0, gap=0, fill="none")
    top = row(m, "Top bar", gap=16, pad=[14, 24, 14, 24], stroke=c["line"], strokeWeight=1, strokeSides=[0, 0, 1, 0])
    text(top, "สินทรัพย์ปริศนา · รายวัน", 16, c["fg"], TH, "SemiBold")
    pill(top, "ซ่อนชื่อและวันที่", c["muted"], c["surface"])
    pill(top, "SMA 20", c["bg"], c["ma1"], EN)
    pill(top, "SMA 50", c["bg"], c["ma2"], EN)
    frame(top, "Spacer", sizingH="fill", sizingV="hug", fill="none", layout="horizontal")
    text(top, "เงินสมมติ ฿100,000 · รอบที่ 7", 14, c["muted"])
    body = row(m, "Body", gap=0, crossAlign="min", sizingV="fill")
    left = col(body, "Chart column", gap=0, sizingV="fill")
    data = series(110, 33, 240.0, 0.0012, 0.02)
    last = data[71][3]
    chart(left, c, 880, 766, data, "Replay chart", ma=[(20, c["ma1"]), (50, c["ma2"])], hidden_from=72,
          hlines=[(last * 0.955, c["down"], "ตัดขาดทุน"), (last, c["accent"], "เข้า"), (last * 1.09, c["up"], "เป้าหมาย")])
    ctl = row(left, "Controls", gap=16, pad=[14, 24, 14, 24], fill=c["card"], stroke=c["line"], strokeWeight=1, strokeSides=[1, 0, 0, 0])
    button(ctl, "แท่งถัดไป", c)
    button(ctl, "เดินหน้า 5 แท่ง", c, "secondary")
    text(ctl, "แท่งที่ 72 จาก 110", 14, c["muted"])
    frame(ctl, "Spacer", sizingH="fill", sizingV="hug", fill="none", layout="horizontal")
    text(ctl, "กำไรขาดทุนที่ยังเปิดอยู่  +฿1,240", 14, c["up"], TH, "Medium")
    panel = frame(body, "Side panel", w=328, layout="vertical", sizingH="fixed", sizingV="fill", padding=20, gap=20, fill=c["card"],
                  stroke=c["line"], strokeWeight=1, strokeSides=[0, 0, 0, 1])
    pl = col(panel, "Plan", gap=10)
    text(pl, "แผนเทรดของฉัน", 16, c["fg"], TH, "SemiBold")
    for ok, t in [(True, "ราคาปิดเหนือ SMA 20"), (True, "ตั้งจุดตัดขาดทุนแล้ว"), (True, "เสี่ยงไม่เกิน 1% ต่อครั้ง"), (False, "กำไรต่อความเสี่ยงอย่างน้อย 2")]:
        r = row(pl, f"Rule {t}", gap=10)
        d = frame(r, "Mark", 20, 20, layout="horizontal", mainAlign="center", crossAlign="center", cornerRadius=10,
                  fill=c["goodSoft"] if ok else c["hintSoft"], sizingH="fixed", sizingV="fixed")
        text(d, "✓" if ok else "!", 12, c["good"] if ok else c["hint"], EN, "Bold")
        text(r, t, 14, c["fg"] if ok else c["hint"], sizingH="fill", textAutoResize="height")
    tk = col(panel, "Ticket", gap=12, pad=16, fill=c["surface"], cornerRadius=16)
    text(tk, "ส่งคำสั่ง", 16, c["fg"], TH, "SemiBold")
    seg = row(tk, "Order type", gap=4, pad=4, fill=c["card"], cornerRadius=12)
    for i, t in enumerate(["Market", "Limit", "Stop"]):
        b = frame(seg, f"Type {t}", layout="horizontal", mainAlign="center", padding=[6, 0, 6, 0], sizingH="fill", sizingV="hug",
                  cornerRadius=8, fill=c["accentSoft"] if i == 0 else "none")
        text(b, t, 13, c["accent"] if i == 0 else c["muted"], EN, "Medium")
    for k, v in [("จำนวน", "40 หน่วย"), ("จุดตัดขาดทุน", f"{last * 0.955:,.2f}"), ("เป้าหมาย", f"{last * 1.09:,.2f}")]:
        r = row(tk, f"Field {k}", mainAlign="spaceBetween", pad=[10, 12, 10, 12], fill=c["card"], cornerRadius=12)
        text(r, k, 14, c["muted"])
        text(r, v, 14, c["fg"], EN if k != "จำนวน" else TH, "Medium")
    risk = col(tk, "Risk summary", gap=2)
    text(risk, "ถ้าโดนตัดขาดทุน เสีย ฿1,000 (1.0% ของเงินทุน)", 13, c["muted"], sizingH="fill", textAutoResize="height")
    text(risk, "กำไรต่อความเสี่ยง 2.0 · รวมค่าธรรมเนียมแล้ว", 13, c["muted"], sizingH="fill", textAutoResize="height")
    br = row(tk, "Buttons", gap=8)
    button(br, "ซื้อ", c, "up", fill_w=True)
    button(br, "ขาย", c, "down", fill_w=True)
    text(panel, "ผลในห้องฝึกไม่เท่ากับผลในตลาดจริง", 13, c["faint"], sizingH="fill", textAutoResize="height")


GAP = W + 120
screens = [(home, "1 · วันนี้"), (roadmap, "2 · Road map"), (lesson, "3 · บทเรียน: แบบฝึกหัดตีเส้น"),
           (lesson_result, "4 · บทเรียน: ผลคำตอบ"), (replay, "5 · ห้องฝึกเทรดย้อนกราฟ")]
for i, (fn, lab) in enumerate(screens):
    fn(i * GAP, DARK, lab)
YOFF[0] = H + 160
home(0, LIGHT, "6 · วันนี้ (สว่าง)")
replay(GAP, LIGHT, "7 · ห้องฝึกเทรดย้อนกราฟ (สว่าง)")

if __name__ == "__main__":
    json.dump(steps, open(sys.argv[1], "w"), ensure_ascii=False, indent=0)
    print(len(steps), "steps")
