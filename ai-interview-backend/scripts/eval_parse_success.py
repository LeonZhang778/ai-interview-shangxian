"""简历版面阅读顺序对照评测：改造前(0.16) vs 改造后(0.03)。

样本 = 35 组合成版面，走生产函数 _extract_page_text。
判定「成功」= 解析出的行序与真值完全一致（位置准确率 100%）。
"""
import json
import sys

sys.path.insert(0, ".")

import app.services.client.document_parser as dp  # noqa: E402

PAGE_W, PAGE_H = 595.0, 842.0
LEFT, SIZE, LINE_H, ROW_PITCH = 45.0, 10.0, 12.0, 20.0
COL_W = 200.0


class FakePage:
    def __init__(self, words):
        self._words, self.width, self.height = words, PAGE_W, PAGE_H

    def extract_words(self):
        return self._words


def w(text, x0, top):
    return {"text": text, "x0": x0, "x1": x0 + len(text) * SIZE * 0.55,
            "top": top, "bottom": top + LINE_H, "size": SIZE}


def fill(prefix, width):
    n = int(width / (SIZE * 0.55))
    return (prefix + "x" * n)[:n]


def make(kind, gap=0, rows=8):
    words, expect = [], []
    if kind == "single":
        for i in range(rows):
            t = fill(f"S{i}", COL_W * 2.2)
            words.append(w(t, LEFT, 60 + i * ROW_PITCH))
            expect.append(t)
    elif kind == "short":
        for i in range(rows):
            t = fill(f"S{i}", COL_W * 0.5)
            words.append(w(t, LEFT, 60 + i * ROW_PITCH))
            expect.append(t)
    elif kind == "centered":
        for i in range(rows):
            if i == rows // 2:
                t = "CENTERED TITLE"
                words.append(w(t, (PAGE_W - len(t) * SIZE * 0.55) / 2, 60 + i * ROW_PITCH))
            else:
                t = fill(f"S{i}", COL_W * 2.2)
                words.append(w(t, LEFT, 60 + i * ROW_PITCH))
            expect.append(t)
    elif kind == "two_col":
        half = rows // 2
        for i in range(half):
            t = fill(f"L{i}", COL_W)
            words.append(w(t, LEFT, 60 + i * ROW_PITCH))
            expect.append(t)
        for i in range(half):
            t = fill(f"R{i}", COL_W)
            words.append(w(t, LEFT + COL_W + gap, 60 + i * ROW_PITCH))
            expect.append(t)
    return words, expect


SAMPLES = (
    [("single", 0)] * 5 + [("short", 0)] * 5 + [("centered", 0)] * 5
    + [("two_col", 20)] * 5 + [("two_col", 30)] * 5
    + [("two_col", 45)] * 5 + [("two_col", 60)] * 5
)


def score(ratio):
    dp.COLUMN_GAP_RATIO = ratio
    ok = 0
    detail = []
    for kind, gap in SAMPLES:
        words, expect = make(kind, gap)
        text, _ = dp._extract_page_text(FakePage(words))
        # 标题识别会给行加 "## " 前缀，比对时剥离
        lines = [ln.strip().lstrip("#").strip() for ln in text.split("\n") if ln.strip()]
        acc = sum(1 for i, e in enumerate(expect) if i < len(lines) and lines[i] == e) / len(expect)
        passed = acc == 1.0
        ok += int(passed)
        detail.append({"kind": kind, "gap": gap, "accuracy": round(acc, 3), "pass": passed})
    return ok, detail


def main():
    original = dp.COLUMN_GAP_RATIO
    out = {}
    for ratio in (0.16, 0.03):
        ok, detail = score(ratio)
        out[f"ratio_{ratio}"] = {
            "threshold_pt": round(ratio * PAGE_W, 1),
            "samples": len(SAMPLES),
            "passed": ok,
            "success_rate": round(ok / len(SAMPLES), 3),
            "failed_cases": sorted({f"{d['kind']}{d['gap'] or ''}" for d in detail if not d["pass"]}),
        }
    dp.COLUMN_GAP_RATIO = original
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
