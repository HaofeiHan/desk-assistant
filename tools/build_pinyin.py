#!/usr/bin/env python3
"""Build static/data/pinyin.json — the offline pinyin dictionary used by the on-screen keyboard.

Only needed when you want to regenerate the dictionary (the generated file is committed):
    pip install jieba pypinyin
    python3 tools/build_pinyin.py

Format: {"mingtian": "明天,名天,...", "ni": "你,尼,..."}  (keys: toneless pinyin, ü written as v;
candidates: most frequent first). Word frequencies come from jieba's dict.txt, pinyin from pypinyin.
"""
import json
import os
import re
import sys
from collections import defaultdict

import jieba
from pypinyin import Style, lazy_pinyin, pinyin

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "data", "pinyin.json")
MAX_WORDS = 70000      # multi-char words kept (by frequency)
MAX_PER_KEY = 30       # candidates kept per pinyin key
CJK = re.compile(r"^[一-鿿]+$")

# words this app's user types a lot: make sure they rank first for their reading
BOOST = ["估时", "事项", "日程", "提醒", "助手", "桌面", "作业", "报告", "展示", "汇报", "开会", "复习",
         "考试", "论文", "项目", "截止", "明天", "今天", "下午", "晚上", "早上", "分钟", "小时", "完成",
         "拖延", "专注", "休息", "吃饭", "运动", "买菜", "写作业", "做饭", "洗澡", "睡觉"]


def toneless(word):
    return "".join(lazy_pinyin(word, style=Style.NORMAL)).replace("ü", "v")


def main():
    dict_path = os.path.join(os.path.dirname(jieba.__file__), "dict.txt")
    freq = {}
    for line in open(dict_path, encoding="utf8"):
        parts = line.split()
        if len(parts) >= 2 and CJK.match(parts[0]) and parts[1].isdigit():
            freq[parts[0]] = int(parts[1])

    entries = defaultdict(dict)  # key -> {text: score}

    def add(key, text, score):
        if not re.fullmatch(r"[a-zv]+", key):
            return
        if entries[key].get(text, -1) < score:
            entries[key][text] = score

    # single characters: GB2312 (simplified, ~6.7k) so rare characters never clutter the list
    for cp in range(0x4E00, 0xA000):
        ch = chr(cp)
        try:
            ch.encode("gb2312")
        except UnicodeEncodeError:
            continue
        score = freq.get(ch, 0)
        for reading in {r[0] for r in pinyin(ch, style=Style.NORMAL, heteronym=True)}:
            key = reading.replace("ü", "v")
            add(key, ch, score)
            if "v" in key:                         # people also type nu / lu for nv / lv
                add(key.replace("v", "u"), ch, score * 0.05)

    # multi-char words
    words = sorted((w for w in freq if len(w) >= 2 and len(w) <= 6), key=lambda w: -freq[w])[:MAX_WORDS]
    for w in words:
        key = toneless(w)
        add(key, w, freq[w])
        if "v" in key:
            add(key.replace("v", "u"), w, freq[w] * 0.05)

    top = max(freq.values()) * 10
    for w in BOOST:
        add(toneless(w), w, top)

    out = {}
    for key in sorted(entries):
        cands = sorted(entries[key].items(), key=lambda kv: -kv[1])[:MAX_PER_KEY]
        out[key] = ",".join(t for t, _ in cands)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    size = os.path.getsize(OUT)
    print(f"{len(out)} keys, {size / 1024:.0f} KB -> {os.path.normpath(OUT)}")
    if size > 3_000_000:
        sys.exit("dictionary too large for the Pi — lower MAX_WORDS")


if __name__ == "__main__":
    main()
