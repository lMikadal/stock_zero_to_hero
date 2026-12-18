#!/usr/bin/env python3
"""Generate the FigCraft script for the ui-v2 proposal: "an annotated chart on a study desk".

Usage (from design/ui-v2):
    python3 build.py /tmp/ui-v2.json
    figcraft-cli run /tmp/ui-v2.json --out ui-v2.figcraft
    figcraft-cli export ui-v2.figcraft --out screens --scale 1

Layer ids are assumed to follow creation order starting at 2, so the script only works on a new document.
Chart data and learner scores in the screens are synthetic (fixed seeds), not real.

The system, in short (see ../README.md for the reasons):
  - Green and red belong to candles only. Nothing else in the interface is green or red.
  - Yellow is the learner's highlighter: the one main action of a screen and the marks the learner makes on a chart.
  - Blue is the teacher's pen: the answer key, links and glossary terms.
  - Serif Thai for what the lesson says, looped Thai for what the interface says, Inter for numbers and tickers.
  - Sheets (charts, tickets) have a 4px corner like paper; things you press have 8px. No pills, no cards inside cards.
"""
import json
import random
import sys

SERIF, SANS, NUM = "Noto Serif Thai", "Noto Sans Thai Looped", "Inter"
W, H = 1440, 900

DAY = dict(
    desk="#E9EEF0", sheet="#FBFCFC", ink="#152238", pencil="#566375", faint="#8C97A6", rule="#C5CED6", grid="#E3E9EC",
    marker="#FFD84D", markerSoft="#FFF3BF", onMarker="#152238", pen="#2B50C8", up="#1E8E6A", down="#C9413C",
    ma1="#8A5A00", ma2="#2B50C8", veil="#E9EEF0",
)
NIGHT = dict(
    desk="#101826", sheet="#172133", ink="#E9EEF5", pencil="#9AA8BC", faint="#6C7B92", rule="#2C3A50", grid="#1F2B3F",
    marker="#FFD84D", markerSoft="#3A3414", onMarker="#152238", pen="#8FA8FF", up="#3DBE93", down="#EE6F68",
    ma1="#E0B45A", ma2="#8FA8FF", veil="#101826",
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


def text(parent, s, size=15, color="#000", font=SANS, weight=400, x=0, y=0, **props):
    pr = {"fontFamily": font, "fontWeight": weight, "fontSize": size, "fill": color}
    if font != NUM:
        pr["lineHeight"] = "150%"
    pr.update(props)
    p = {"text": s, "x": x, "y": y, "props": pr, "select": False}
    if parent is not None:
        p["parent"] = parent
    return _add("text.create", p)


def para(parent, s, size=16, color="#000", font=SANS, weight=400, **props):
    props.setdefault("lineHeight", "165%")
    return text(parent, s, size, color, font, weight, sizingH="fill", textAutoResize="height", **props)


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


def spacer(parent):
    return frame(parent, "Spacer", sizingH="fill", sizingV="fill", fill="none", layout="vertical")


def button(parent, label, c, kind="marker", stretch=False):
    """marker: the one main action. plain: any other action. up / down: buy and sell, the only coloured buttons."""
    fill = {"marker": c["marker"], "plain": "none", "up": c["up"], "down": c["down"]}[kind]
    color = {"marker": c["onMarker"], "plain": c["ink"], "up": c["sheet"], "down": c["sheet"]}[kind]
    props = dict(layout="horizontal", mainAlign="center", crossAlign="center", padding=[11, 22, 11, 22],
                 sizingH="fill" if stretch else "hug", sizingV="hug", cornerRadius=8, fill=fill)
    if kind == "plain":
        props.update(stroke=c["ink"], strokeWeight=1.5)
    b = frame(parent, f"Button / {label}", **props)
    text(b, label, 16, color, SANS, 600)
    return b


# ---------------------------------------------------------------- chart
def series(n, seed, start=100.0, drift=0.0006, vol=0.018):
    rnd = random.Random(seed)
    out, px = [], start
    for _ in range(n):
        o = px * (1 + rnd.gauss(0, vol / 3))
        cl = o * (1 + rnd.gauss(drift, vol))
        hi = max(o, cl) * (1 + abs(rnd.gauss(0, vol / 2)))
        lo = min(o, cl) * (1 - abs(rnd.gauss(0, vol / 2)))
        out.append((o, hi, lo, cl, min(1.0, rnd.uniform(0.35, 0.8) * (1.5 if abs(cl - o) / o > vol else 1.0))))
        px = cl
    return out


def sma(vals, k):
    return [None if i < k - 1 else sum(vals[i - k + 1:i + 1]) / k for i in range(len(vals))]


def graph_paper(f, c, w, h, cell=24):
    path = "".join(f"M{x} 0V{h}" for x in range(cell, int(w), cell)) + "".join(f"M0 {y}H{w}" for y in range(cell, int(h), cell))
    vector(f, path, "Graph paper", stroke=c["grid"])


def chart(parent, c, w, h, data, name="Chart", ma=(), marks=(), keys=(), levels=(), volume=True, hidden_from=None, axis=True):
    """Candles on graph paper.
    marks:  [(price, label)]  the learner's highlighter strokes
    keys:   [(price, label)]  the teacher's pen (answer key)
    levels: [(price, colour, label)]  thin dashed order levels
    """
    f = frame(parent, name, w, h, fill=c["sheet"], clip=True, cornerRadius=4, stroke=c["rule"], strokeWeight=1)
    graph_paper(f, c, w, h)
    axis_w = 72 if axis else 0
    vol_h = int(h * 0.14) if volume else 0
    pw, ph = w - axis_w - 16, h - vol_h - 44
    top = 20
    shown = data if hidden_from is None else data[:hidden_from]
    lo = min(d[2] for d in shown) * 0.985
    hi = max(d[1] for d in shown) * 1.015
    step = pw / len(data)
    bw = max(2.0, step * 0.6)

    def X(i):
        return 8 + step * (i + 0.5)

    def Y(p):
        return top + (hi - p) / (hi - lo) * ph

    for price, label in marks:
        y = Y(price)
        vector(f, f"M0 {y:.1f}H{w - axis_w}", f"Highlighter {label}", stroke=c["marker"], weight=10, opacity=0.75, strokeCap="round")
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
                vh = v * vol_h
                vol += f"M{x - bw / 2:.1f} {h - 10 - vh:.1f}h{bw:.1f}v{vh:.1f}h{-bw:.1f}z"
        if wick:
            vector(f, wick, "Wicks", stroke=colour, weight=1.2)
            vector(f, body, "Bodies", fill=colour)
        if vol:
            vector(f, vol, "Volume", fill=colour, opacity=0.35)
    closes = [d[3] for d in shown]
    for k, colour in ma:
        pts = [(X(i), Y(v)) for i, v in enumerate(sma(closes, k)) if v is not None]
        if len(pts) > 1:
            vector(f, "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts), f"SMA {k}", stroke=colour, weight=1.6)
    for price, label in keys:
        y = Y(price)
        vector(f, f"M0 {y:.1f}H{w - axis_w}", f"Pen {label}", stroke=c["pen"], weight=2)
    for price, colour, label in levels:
        vector(f, f"M0 {Y(price):.1f}H{w - axis_w}", f"Level {label}", stroke=colour, weight=1.5, dashes=[7, 5])
    if hidden_from is not None:
        x = X(hidden_from) - step / 2
        frame(f, "Not revealed", w - axis_w - x, h, x=x, y=0, fill=c["veil"], opacity=0.7)
        vector(f, f"M{x:.1f} 0V{h}", "Now", stroke=c["ink"], weight=1.5)
        text(f, "แท่งถัดไปยังไม่เปิด", 14, c["pencil"], SANS, 400, x=x + 14, y=top)
    if axis:
        frame(f, "Axis", axis_w, h, x=w - axis_w, y=0, fill=c["sheet"], stroke=c["rule"], strokeWeight=1, strokeSides=[0, 0, 0, 1])
        for k in range(6):
            p = hi - (hi - lo) * k / 5
            text(f, f"{p:,.2f}", 12, c["pencil"], NUM, 400, x=w - axis_w + 10, y=top + ph * k / 5 - 8, features={"tnum": True})
        tags = [(p, c["marker"], c["onMarker"], lab) for p, lab in marks] + [(p, c["pen"], c["sheet"], lab) for p, lab in keys] + \
               [(p, col_, c["sheet"], lab) for p, col_, lab in levels]
        for price, bg, fg, lab in tags:
            t = frame(f, f"Tag {lab}", x=w - axis_w - 1, y=Y(price) - 12, layout="horizontal", padding=[1, 8, 1, 8], sizingH="hug",
                      sizingV="hug", fill=bg, cornerRadius=2)
            text(t, lab, 13, fg, SANS, 600)
    return f


# ---------------------------------------------------------------- the learner's own chart
MODULES = [("ร1", "พื้นฐานการลงทุน", 14), ("ร2", "อ่านกราฟ", 24), ("ร3", "เครื่องมือช่วยเทรด", 22), ("ร4", "แผนเทรดและคุมความเสี่ยง", 12)]
DONE = 22  # ร1 complete, ร2 up to lesson 8


def my_chart(parent, c, w, h, name="My learning chart"):
    """One candle per finished lesson: it opens at the first score and closes at the latest one, so a lesson the learner
    improved on is an up candle. Lessons not reached are empty slots; today's lesson is marked with the highlighter."""
    f = frame(parent, name, w, h, fill=c["sheet"], clip=True, cornerRadius=4, stroke=c["rule"], strokeWeight=1)
    graph_paper(f, c, w, h)
    total = sum(m[2] for m in MODULES)
    left, right, top, base = 56, 16, 18, h - 46
    step = (w - left - right) / total
    bw = step * 0.5
    rnd = random.Random(5)

    def X(i):
        return left + step * (i + 0.5)

    def Y(score):
        return top + (100 - score) / 60 * (base - top)

    for s in (100, 80, 60):
        text(f, f"{s}%", 12, c["pencil"], NUM, 400, x=14, y=Y(s) - 8)
    vector(f, f"M{left} {Y(80):.1f}H{w - right}", "Pass line", stroke=c["pencil"], weight=1, dashes=[3, 4])
    up_w, up_b, dn_w, dn_b = "", "", "", ""
    for i in range(DONE):
        first = rnd.choice([55, 60, 70, 75, 80, 85, 90, 100])
        latest = min(100, max(first, rnd.choice([80, 85, 90, 100, 100]))) if rnd.random() > 0.15 else max(50, first - 10)
        lo_, hi_ = min(first, latest) - rnd.choice([0, 0, 5]), max(first, latest)
        x = X(i)
        wick = f"M{x:.1f} {Y(hi_):.1f}V{Y(lo_):.1f}"
        y0, y1 = Y(max(first, latest)), Y(min(first, latest))
        body = f"M{x - bw / 2:.1f} {y0:.1f}h{bw:.1f}v{max(4.0, y1 - y0):.1f}h{-bw:.1f}z"
        if latest >= first:
            up_w, up_b = up_w + wick, up_b + body
        else:
            dn_w, dn_b = dn_w + wick, dn_b + body
    vector(f, up_w, "Improved wicks", stroke=c["up"], weight=1.2)
    vector(f, up_b, "Improved", fill=c["up"])
    vector(f, dn_w, "Dropped wicks", stroke=c["down"], weight=1.2)
    vector(f, dn_b, "Dropped", fill=c["down"])
    frame(f, "Today", step, base - top + 8, x=X(DONE) - step / 2, y=top - 4, fill=c["marker"], opacity=0.75, cornerRadius=2)
    slots = "".join(f"M{X(i):.1f} {base - 3:.1f}v3" for i in range(DONE + 1, total))
    vector(f, slots, "Lessons to come", stroke=c["faint"], weight=1.5)
    at = 0
    for code, title, n in MODULES:
        x0, x1 = left + step * at, left + step * (at + n)
        vector(f, f"M{x0 + 3:.1f} {base + 8}v6H{x1 - 3:.1f}v-6", f"Bracket {code}", stroke=c["ink"] if at < DONE + 1 else c["faint"], weight=1.2)
        done = max(0, min(n, DONE - at))
        text(f, f"{code} {title}" if w >= 1200 else code, 13, c["ink"] if at < DONE + 1 else c["faint"], SANS, 600 if at <= DONE < at + n else 400, x=x0 + 3, y=base + 17)
        text(f, f"{done}/{n}", 12, c["pencil"], NUM, 400, x=x1 - 38, y=base + 20)
        at += n
    return f


# ---------------------------------------------------------------- shell
NAV = ["วันนี้", "Road map", "ห้องกราฟ", "ห้องฝึกเทรด", "พจนานุกรม", "ความคืบหน้า"]
YOFF = [0]


def screen(name, x, c, label):
    y = YOFF[0]
    text(None, label, 16, "#6C7B92", SANS, 500, x=x, y=y - 44)
    return frame(None, name, W, H, x, y, fill=c["desk"], layout="vertical", padding=0, gap=0, clip=True)


def topnav(s, c, active):
    bar = row(s, "Top nav", gap=36, pad=[0, 40, 0, 40], h=64, sizingV="fixed", stroke=c["rule"], strokeWeight=1, strokeSides=[0, 0, 1, 0])
    text(bar, "เทรดจากศูนย์", 20, c["ink"], SERIF, 700)
    nav = row(bar, "Links", gap=28, sizingH="hug", sizingV="fill")
    for item in NAV:
        on = item == active
        it = frame(nav, f"Nav / {item}", layout="vertical", mainAlign="center", sizingH="hug", sizingV="fill", fill="none",
                   stroke=c["ink"] if on else "none", strokeWeight=3, strokeSides=[0, 0, 1, 0])
        text(it, item, 15, c["ink"] if on else c["pencil"], NUM if item == "Road map" else SANS, 600 if on else 400)
    spacer(bar)
    text(bar, "เรียนต่อเนื่อง 12 วัน", 14, c["pencil"])
    return bar


# ---------------------------------------------------------------- screens
def home(x, c, label):
    s = screen("Home", x, c, label)
    topnav(s, c, "วันนี้")
    body = row(s, "Body", gap=48, pad=[36, 40, 28, 40], crossAlign="min")
    left = frame(body, "Lesson", w=470, layout="vertical", sizingH="fixed", sizingV="hug", gap=20, fill="none")
    text(left, "บทของวันนี้ อยู่ในโมดูล ร2 อ่านกราฟ", 15, c["pencil"])
    para(left, "ตีเส้นแนวนอน\nด้วยตัวเอง", 46, c["ink"], SERIF, 700, lineHeight="128%")
    para(left, "จบบทนี้ คุณจะใช้เครื่องมือตีเส้นวางแนวรับแนวต้านบนกราฟได้เอง", 17, c["ink"])
    act = row(left, "Actions", gap=16, pad=[8, 0, 0, 0])
    button(act, "เริ่มบทเรียน", c)
    text(act, "ใช้เวลาราว 18 นาที", 14, c["pencil"])
    rev = col(left, "Review", gap=6, pad=[20, 0, 0, 0], stroke=c["rule"], strokeWeight=1, strokeSides=[1, 0, 0, 0])
    text(rev, "มี 3 หัวข้อถึงเวลาทบทวน", 17, c["ink"], SANS, 600)
    para(rev, "ไส้เทียน ช่วงเวลาของกราฟ และส่วนต่างราคา", 15, c["pencil"])
    text(rev, "ทบทวน 5 นาที", 15, c["pen"], SANS, 600, textDecoration="underline")
    chart(body, c, 842, 440, series(80, 7), "Today's chart", marks=[(103.6, "แนวรับ")], volume=False, axis=True)
    foot = col(s, "My chart", gap=10, pad=[0, 40, 32, 40])
    hd = row(foot, "Heading", gap=16, crossAlign="baseline")
    text(hd, "กราฟการเรียนของฉัน", 20, c["ink"], SERIF, 700)
    text(hd, "หนึ่งแท่งคือหนึ่งบท เปิดที่คะแนนครั้งแรก ปิดที่คะแนนล่าสุด แท่งเขียวคือบทที่คุณทำได้ดีขึ้น", 14, c["pencil"])
    my_chart(foot, c, 1360, 262)


def roadmap(x, c, label):
    s = screen("Road map", x, c, label)
    topnav(s, c, "Road map")
    body = row(s, "Body", gap=48, pad=[36, 40, 32, 40], crossAlign="min", sizingV="fill")
    left = col(body, "Foundation", gap=20)
    hd = col(left, "Head", gap=6)
    text(hd, "พื้นฐานร่วม", 36, c["ink"], SERIF, 700, lineHeight="130%")
    para(hd, "ทุกคนเรียนสี่โมดูลนี้ จบ ร1 แล้วเริ่มทำความรู้จักเส้นทางที่สนใจได้เลย จบ ร4 แล้วจึงเริ่มเทรดในเส้นทางนั้น", 16, c["pencil"])
    my_chart(left, c, 860, 300)
    lst = col(left, "Modules", gap=0)
    at = 0
    for code, title, n in MODULES:
        done = max(0, min(n, DONE - at))
        state = "จบแล้ว" if done == n else (f"กำลังเรียน บทที่ {done + 1} จาก {n}" if done or at == DONE else f"เปิดเมื่อผ่าน {MODULES[[m[0] for m in MODULES].index(code) - 1][0]}")
        live = done or at == DONE
        r = row(lst, f"Module {code}", gap=20, pad=[14, 0, 14, 0], stroke=c["rule"], strokeWeight=1, strokeSides=[1, 0, 0, 0])
        text(r, code, 22, c["ink"] if live else c["faint"], SERIF, 700, width=44)
        text(r, title, 17, c["ink"] if live else c["faint"], SANS, 600 if 0 < done < n else 400, sizingH="fill")
        text(r, state, 15, c["ink"] if 0 < done < n else c["pencil"] if live else c["faint"])
        at += n
    right = frame(body, "Tracks", w=452, layout="vertical", sizingH="fixed", sizingV="hug", gap=16, fill="none")
    hd2 = col(right, "Head", gap=6, pad=[12, 0, 0, 0])
    text(hd2, "เส้นทาง", 24, c["ink"], SERIF, 700)
    para(hd2, "เลือกตามความสนใจ ไม่ต้องเรียนครบทุกเส้นทาง รุ่นนี้ยังไม่เปิดเส้นทางใด", 15, c["pencil"])
    tl = col(right, "List", gap=0)
    for name, sub in [("หุ้น", "งบการเงิน วิเคราะห์หุ้นทั้งตัว และเทรดแบบถือหลายวัน"), ("ทองคำ", "ทองในไทย ราคาทองโลก และช่องทางลงทุน"),
                      ("ค่าเงิน", "คู่เงิน เลเวอเรจ และข่าวเศรษฐกิจ"), ("ฟิวเจอร์ส", "สัญญา เงินประกัน และวันหมดอายุ"),
                      ("ออปชัน", "Call กับ Put และกลยุทธ์พื้นฐาน"), ("คริปโต", "เหรียญ กระดานเทรด และความเสี่ยงเฉพาะ"),
                      ("MT5", "ใช้โปรแกรม ทดสอบย้อนหลัง และเขียนระบบเทรด"), ("Day trade", "กราฟรายนาทีและการเทรดจบในวัน"),
                      ("บอทเทรด", "เขียนกติกาเทรดเป็นโค้ดและทดสอบ")]:
        r = row(tl, f"Track {name}", gap=16, pad=[11, 0, 11, 0], stroke=c["rule"], strokeWeight=1, strokeSides=[1, 0, 0, 0], crossAlign="baseline")
        text(r, name, 17, c["pencil"], NUM if name in ("MT5", "Day trade") else SANS, 600, width=96)
        text(r, sub, 14, c["faint"], sizingH="fill")


def player_top(wrap, c, pos, frac):
    top = row(wrap, "Top bar", gap=24, pad=[0, 40, 0, 40], h=56, sizingV="fixed", stroke=c["rule"], strokeWeight=1, strokeSides=[0, 0, 1, 0])
    text(top, "ออกจากบทเรียน", 15, c["pencil"], SANS, 400, textDecoration="underline")
    t = frame(top, "Progress", h=6, layout="horizontal", sizingH="fill", sizingV="fixed", fill=c["rule"], cornerRadius=3, clip=True)
    frame(t, "Done", w=int(1000 * frac), h=6, fill=c["ink"], cornerRadius=3)
    text(top, pos, 15, c["pencil"])


def lesson(x, c, label):
    s = screen("Lesson / draw", x, c, label)
    player_top(s, c, "ข้อ 4 จาก 7", 4 / 7)
    body = row(s, "Body", gap=40, pad=[32, 40, 24, 40], crossAlign="min", sizingV="fill")
    left = frame(body, "Task", w=400, layout="vertical", sizingH="fixed", sizingV="hug", gap=18, fill="none")
    para(left, "ตีเส้นแนวรับของกราฟนี้", 34, c["ink"], SERIF, 700, lineHeight="135%")
    para(left, "หยิบเครื่องมือเส้นแนวนอน แล้ววางเส้นที่ระดับราคาที่ราคาลงมาแล้วเด้งกลับอย่างน้อยสองครั้ง", 17, c["ink"])
    hint = col(left, "Hint", gap=4, pad=[0, 0, 0, 16], stroke=c["marker"], strokeWeight=4, strokeSides=[0, 0, 0, 1])
    text(hint, "คำใบ้", 15, c["ink"], SANS, 600)
    para(hint, "มองหาจุดต่ำที่อยู่ระดับใกล้กัน ไม่ต้องตรงกันพอดี", 15, c["pencil"])
    gl = row(left, "Glossary", gap=8, crossAlign="baseline")
    text(gl, "แนวรับ (Support)", 15, c["pen"], SANS, 600, textDecoration="underline")
    text(gl, "คืออะไร", 15, c["pencil"])
    right = col(body, "Chart side", gap=10)
    tools = row(right, "Tools", gap=4)
    for i, t in enumerate(["เส้นแนวโน้ม", "เส้นแนวนอน", "กรอบราคา", "Fibonacci", "ข้อความ", "ลบ"]):
        on = i == 1
        b = frame(tools, f"Tool {t}", layout="horizontal", padding=[7, 14, 7, 14], sizingH="hug", sizingV="hug", cornerRadius=8,
                  fill=c["markerSoft"] if on else "none", stroke=c["ink"] if on else "none", strokeWeight=1.5)
        text(b, t, 14, c["ink"] if on else c["pencil"], NUM if t == "Fibonacci" else SANS, 600 if on else 400)
    spacer(tools)
    text(tools, "KO รายวัน", 15, c["ink"], NUM, 600)
    chart(right, c, 920, 636, series(90, 21, 58.0, 0.0002, 0.012), "Exercise chart", marks=[(56.2, "เส้นของคุณ")])
    bottom = row(s, "Bottom bar", gap=16, pad=[0, 40, 0, 40], h=76, sizingV="fixed", mainAlign="spaceBetween", fill=c["sheet"],
                 stroke=c["rule"], strokeWeight=1, strokeSides=[1, 0, 0, 0])
    text(bottom, "วางแล้ว 1 เส้น ลากเพื่อขยับได้", 15, c["pencil"])
    button(bottom, "ตรวจคำตอบ", c)


def lesson_result(x, c, label):
    s = screen("Lesson / result", x, c, label)
    player_top(s, c, "ข้อ 4 จาก 7", 4 / 7)
    body = row(s, "Body", gap=40, pad=[32, 40, 24, 40], crossAlign="min", sizingV="fill")
    left = frame(body, "Task", w=400, layout="vertical", sizingH="fixed", sizingV="hug", gap=18, fill="none")
    para(left, "ตีเส้นแนวรับของกราฟนี้", 34, c["ink"], SERIF, 700, lineHeight="135%")
    why = col(left, "Why", gap=6, pad=[0, 0, 0, 16], stroke=c["pen"], strokeWeight=4, strokeSides=[0, 0, 0, 1])
    text(why, "ทำไมเส้นนี้ถูก", 15, c["pen"], SANS, 600)
    para(why, "ราคาลงมาแตะบริเวณ 56 แล้วเด้งกลับสามครั้ง เส้นของคุณห่างจากเส้นเฉลย 0.8% อยู่ในระยะที่ยอมรับ", 16, c["ink"])
    para(left, "แนวรับเป็นบริเวณ ไม่ใช่ราคาเดียว สองคนตีต่างกันเล็กน้อยก็ถูกทั้งคู่ได้", 15, c["pencil"])
    right = col(body, "Chart side", gap=10)
    lg = row(right, "Legend", gap=20, h=36, sizingV="fixed")
    for colour, lab in [(c["marker"], "ปากกาเน้นข้อความคือเส้นของคุณ"), (c["pen"], "ปากกาน้ำเงินคือเส้นเฉลย")]:
        it = row(lg, f"Legend {lab}", gap=8, sizingH="hug")
        frame(it, "Swatch", 28, 8 if colour == c["marker"] else 3, fill=colour, cornerRadius=2, sizingH="fixed", sizingV="fixed")
        text(it, lab, 14, c["pencil"])
    spacer(lg)
    text(lg, "KO รายวัน", 15, c["ink"], NUM, 600)
    chart(right, c, 920, 636, series(90, 21, 58.0, 0.0002, 0.012), "Result chart", marks=[(56.2, "ของคุณ")], keys=[(55.75, "เฉลย")])
    bottom = row(s, "Result bar", gap=16, pad=[0, 40, 0, 40], h=76, sizingV="fixed", mainAlign="spaceBetween", fill=c["ink"])
    rl = row(bottom, "Verdict", gap=14, sizingH="hug")
    ok = frame(rl, "Check", 36, 36, layout="horizontal", mainAlign="center", crossAlign="center", cornerRadius=18, fill=c["marker"],
               sizingH="fixed", sizingV="fixed")
    text(ok, "✓", 20, c["onMarker"], NUM, 700)
    text(rl, "ถูกต้อง", 24, c["desk"], SERIF, 700)
    button(bottom, "ข้อถัดไป", c)


def replay(x, c, label):
    s = screen("Replay room", x, c, label)
    topnav(s, c, "ห้องฝึกเทรด")
    body = row(s, "Body", gap=32, pad=[24, 40, 24, 40], crossAlign="min", sizingV="fill")
    left = col(body, "Chart side", gap=12)
    hd = row(left, "Head", gap=20, crossAlign="baseline")
    text(hd, "รอบที่ 7", 28, c["ink"], SERIF, 700, lineHeight="130%")
    text(hd, "ซ่อนชื่อสินทรัพย์และวันที่ไว้จนจบรอบ", 15, c["pencil"])
    spacer(hd)
    for colour, lab in [(c["ma1"], "SMA 20"), (c["ma2"], "SMA 50")]:
        it = row(hd, f"Legend {lab}", gap=6, sizingH="hug")
        frame(it, "Swatch", 18, 3, fill=colour, sizingH="fixed", sizingV="fixed")
        text(it, lab, 13, c["pencil"], NUM, 500)
    data = series(110, 33, 240.0, 0.0012, 0.02)
    last = data[71][3]
    chart(left, c, 992, 656, data, "Replay chart", ma=[(20, c["ma1"]), (50, c["ma2"])], hidden_from=72,
          levels=[(last * 1.09, c["up"], "เป้าหมาย"), (last, c["ink"], "เข้า"), (last * 0.955, c["down"], "ตัดขาดทุน")])
    ctl = row(left, "Controls", gap=16, pad=[4, 0, 0, 0])
    button(ctl, "เปิดแท่งถัดไป", c)
    button(ctl, "เปิด 5 แท่ง", c, "plain")
    text(ctl, "แท่งที่ 72 จาก 110", 15, c["pencil"])
    spacer(ctl)
    text(ctl, "ยังถืออยู่ 40 หน่วย กำไรตอนนี้", 15, c["pencil"])
    text(ctl, "+฿1,240", 20, c["ink"], NUM, 700)
    panel = frame(body, "Side", w=336, layout="vertical", sizingH="fixed", sizingV="hug", gap=24, fill="none")
    pl = col(panel, "Plan", gap=8, pad=[8, 0, 0, 0])
    text(pl, "แผนเทรดของฉัน", 20, c["ink"], SERIF, 700)
    for ok, t in [(True, "ราคาปิดเหนือ SMA 20"), (True, "ตั้งจุดตัดขาดทุนแล้ว"), (True, "เสี่ยงไม่เกิน 1% ต่อครั้ง"),
                  (False, "กำไรต่อความเสี่ยงยังไม่ถึง 2")]:
        r = row(pl, f"Rule {t}", gap=10, crossAlign="baseline")
        text(r, "✓" if ok else "✗", 15, c["ink"], NUM, 700, width=16)
        text(r, t, 15, c["ink"], SANS, 400 if ok else 600, sizingH="fill")
    tk = col(panel, "Ticket", gap=0, fill=c["sheet"], cornerRadius=4, stroke=c["rule"], strokeWeight=1)
    th = row(tk, "Ticket head", pad=[14, 18, 12, 18], mainAlign="spaceBetween")
    text(th, "ใบสั่งซื้อขาย", 18, c["ink"], SERIF, 700)
    text(th, "ราคาตลาด", 14, c["pen"], SANS, 600, textDecoration="underline")
    for k, v in [("จำนวน", "40"), ("จุดตัดขาดทุน", f"{last * 0.955:,.2f}"), ("เป้าหมาย", f"{last * 1.09:,.2f}")]:
        r = row(tk, f"Field {k}", mainAlign="spaceBetween", pad=[12, 18, 12, 18], stroke=c["rule"], strokeWeight=1, strokeSides=[1, 0, 0, 0])
        text(r, k, 15, c["pencil"])
        text(r, v, 17, c["ink"], NUM, 600, features={"tnum": True})
    rk = col(tk, "Risk", gap=2, pad=[14, 18, 14, 18], fill=c["markerSoft"], stroke=c["rule"], strokeWeight=1, strokeSides=[1, 0, 0, 0])
    text(rk, "ถ้าโดนตัดขาดทุน คุณเสีย", 14, c["ink"])
    r2 = row(rk, "Amount", gap=10, crossAlign="baseline")
    text(r2, "฿1,000", 26, c["ink"], NUM, 700)
    text(r2, "เท่ากับ 1.0% ของเงินทุน", 14, c["ink"])
    br = row(tk, "Buttons", gap=10, pad=[14, 18, 18, 18], stroke=c["rule"], strokeWeight=1, strokeSides=[1, 0, 0, 0])
    button(br, "ซื้อ", c, "up", stretch=True)
    button(br, "ขาย", c, "down", stretch=True)
    para(panel, "ผลในห้องฝึกไม่เท่ากับผลในตลาดจริง ที่นี่ไม่มีแรงกดดันจากเงินจริง", 14, c["faint"])


GAP = W + 120
for i, (fn, lab) in enumerate([(home, "1 วันนี้"), (roadmap, "2 Road map"), (lesson, "3 บทเรียน: ตีเส้นเอง"),
                               (lesson_result, "4 บทเรียน: ผลคำตอบ"), (replay, "5 ห้องฝึกเทรดย้อนกราฟ")]):
    fn(i * GAP, DAY, lab)
YOFF[0] = H + 160
home(0, NIGHT, "6 วันนี้ (กลางคืน)")
lesson_result(GAP, NIGHT, "7 บทเรียน: ผลคำตอบ (กลางคืน)")
replay(2 * GAP, NIGHT, "8 ห้องฝึกเทรดย้อนกราฟ (กลางคืน)")

if __name__ == "__main__":
    json.dump(steps, open(sys.argv[1], "w"), ensure_ascii=False, indent=0)
    print(len(steps), "steps")
