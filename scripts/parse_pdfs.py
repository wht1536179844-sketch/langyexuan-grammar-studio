# -*- coding: utf-8 -*-
import json
import re
from pathlib import Path
import fitz

BASE_DIR = Path(r"C:\Users\ncs54\Desktop\温州浪叶轩-主语法1-50期")
OUT_DIR = Path(r"C:\Users\ncs54\.gemini\antigravity\scratch\langyexuan-grammar-studio\data")
OUT_DIR.mkdir(parents=True, exist_ok=True)

NOTES_PDF = BASE_DIR / "主语法笔记总结1-50完整版.pdf"
QUESTIONS_PDF = BASE_DIR / "主语法完整习题_仅题目1-50期.pdf"
ANSWERS_PDF = BASE_DIR / "主语法完整习题_仅答案与解析1-50期.pdf"

EP_HEAD_RE = re.compile(r"^第\s*(\d+(?:\.\d+)?(?:\s*[-—–~至]\s*\d+(?:\.\d+)?)?)\s*期(.*)$")
Q_START_RE = re.compile(r"^(\d{1,3})\s*[.．、]\s*(.+)$")


def clean_text(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\u3000", " ").replace("\t", " ")
    text = text.replace("’", "'").replace("‘", "'")
    return text


def ep_num_sort_key(ep_label: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", ep_label)
    return float(m.group(1)) if m else 999.0


def classify_stage(ep_label: str, is_v2: bool) -> str:
    if is_v2:
        return "v2"
    n = ep_num_sort_key(ep_label)
    if n <= 10.9:
        return "basic"
    if n <= 24.9:
        return "core"
    return "advanced"


def stage_name(stage: str) -> str:
    return {
        "basic": "基础语法（1-10期）",
        "core": "核心进阶（11-24期）",
        "advanced": "中高阶语法（25-50期）",
        "v2": "v2.0 附加题（240道）",
    }.get(stage, "其他")


def parse_notes() -> list[dict]:
    doc = fitz.open(NOTES_PDF)
    lines_all = []
    for pno, page in enumerate(doc, 1):
        txt = clean_text(page.get_text("text"))
        for raw in txt.splitlines():
            line = raw.strip()
            if not line:
                continue
            if line in ("B 站-温州浪叶轩原创", "B站-温州浪叶轩原创"):
                continue
            if re.match(r"^“.*语法.*”知识点总结", line):
                continue
            if line.startswith("温馨提示：请务必认真看完"):
                continue
            if "要在充分理解视频内容的基础上" in line:
                continue
            lines_all.append((pno, line))

    chapters = []
    cur = None
    for pno, line in lines_all:
        m = EP_HEAD_RE.match(line)
        if m and len(line) < 60:
            ep_label = re.sub(r"\s+", "", m.group(1))
            rest = m.group(2).strip(" ：:()（）")
            title = f"第{ep_label}期" + (f"：{rest}" if rest else "")
            if cur:
                chapters.append(cur)
            cur = {
                "id": f"note-{ep_label}",
                "epLabel": ep_label,
                "stage": classify_stage(ep_label, False),
                "title": title,
                "pageStart": pno,
                "pageEnd": pno,
                "sections": [],
            }
        elif cur:
            cur["pageEnd"] = pno
            # 编号小节标题，如 "1.句子的基本结构" 或 "15.所有语法的核心内容：一句一谓"
            sm = re.match(r"^(\d{1,2})\s*[.．]\s*(.+)$", line)
            if sm and len(line) < 65 and not re.match(r"^\d+\.\d+", line) and ("=" not in line or "：" in line):
                cur["sections"].append({
                    "heading": line,
                    "paragraphs": [],
                })
            else:
                if not cur["sections"]:
                    cur["sections"].append({"heading": "概览要点", "paragraphs": []})
                cur["sections"][-1]["paragraphs"].append(line)

    if cur:
        chapters.append(cur)

    return chapters


def split_zh_en(line: str, is_question_line: bool = False):
    """把 '1.我们爱你=I love you.' 或 '我们爱你=I love you.' 拆分成 (zh, en)"""
    if "=" not in line:
        return None, None
    candidates = [m.start() for m in re.finditer(r"=", line)]
    for pos in candidates:
        left = line[:pos].strip()
        right = line[pos + 1:].strip()
        if not left or not right:
            continue
        has_zh_left = bool(re.search(r"[\u4e00-\u9fff]", left))
        has_en_right = bool(re.search(r"[A-Za-z]", right))
        if not (has_zh_left and has_en_right):
            continue
        # 仅在非题号行时避开解析句前缀
        if not is_question_line and re.match(r"^(主语|谓语|宾语|表语|定语|状语|补语|同位语|这里|此处|其中|注意|例如|比如|即|所以|因为|如果|也就是说|先锁定|把|将|动词|名词|形容词|副词|助动词|连词|介词|答案|提示|翻译|原句|陈述句|疑问句|否定句|特殊情况|备注)", left):
            continue
        if is_question_line and re.match(r"^(主语|谓语|宾语|表语|定语|状语|补语|同位语|注意|备注|特殊情况|例如|比如)\s*$", left):
            continue
        right_clean = right.strip().lstrip("= ").strip()
        return left, right_clean
    return None, None


def extract_clean_en_answer(en_raw: str):
    """尽量提取干净的英文标准答案，把前导题号和尾部多余中文说明拆出来"""
    s = (en_raw or "").strip()
    # 去掉误带的前导题号，如 "1. This is the picture..."
    s = re.sub(r"^\d{1,2}\s*[.．、]\s*(?=[A-Za-z\"'“‘(])", "", s).strip()
    # 英文句末偶发中文全角问号/感叹号/句号统一转为英文标点
    s = re.sub(r"？$", "?", s)
    s = re.sub(r"！$", "!", s)
    s = re.sub(r"。$", ".", s)
    extra = ""
    # 去掉末尾中文括号说明，例如 "It is a book.（这里是……）"
    m = re.match(r"^([A-Za-z0-9\s',.;:?!\"/\-–—’“”\(\)]+?)\s*[（(]([^()（）]*[\u4e00-\u9fff][^()（）]*)[)）]\s*$", s)
    if m:
        s = m.group(1).strip()
        extra = m.group(2).strip()
    # 如果后面直接跟中文解释（非英文），在第一个连续中文前截断（但允许中间的 "或" / "／"）
    m2 = re.search(r"(?<=[.?!])\s+([\u4e00-\u9fff].*)$", s)
    if m2:
        extra = (extra + " " + m2.group(1)).strip()
        s = s[:m2.start()].strip()
    return s, extra


EXP_STEP_BLACKLIST_RE = re.compile(
    r"^(?:先写主干|再写修饰|修饰变从句|合并|第一步|第二步|第三步|第四步|注意|此处|这里|其中|例如|比如|备注|说明|公式|结构|总结|要点|小贴士)"
)

ANS_WATERMARK_RE = re.compile(
    r"^(?:B\s*站[·\-\s]*)?温州浪叶轩原创$|^英语学习\s*Q\s*群[:：]?\s*\d+$"
)


def split_zh_en_relaxed(content: str):
    """从解析题干行拆分 (zh, en_raw)，同时兼容有 '=' 和漏写 '=' 的情况（如 '小蓝会告诉我吗？Will...'）。"""
    zh, en_raw = split_zh_en(content, is_question_line=True)
    if zh and en_raw:
        return zh, en_raw
    # 兜底：中文标点（。？！?!）后直接跟英文句
    m = re.match(r"^([\u4e00-\u9fff][^A-Za-z=]*?[。？！?!])\s*([A-Za-z\"'“‘].+)$", content.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return None, None


def _extract_visual_lines(page):
    """返回页面所有视觉行 [(y0, x0, x1, text), ...]，严格按视觉 (y0, x0) 排序。"""
    d = page.get_text("dict")
    items = []
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for ln in b["lines"]:
            txt = clean_text("".join(sp["text"] for sp in ln["spans"])).strip()
            if not txt:
                continue
            x0, y0, x1, y1 = ln["bbox"]
            items.append((y0, x0, x1, txt))
    items.sort(key=lambda t: (round(t[0], 1), round(t[1], 1)))
    return items


def extract_questions_by_unit_from_questions_pdf() -> dict[str, dict[int, dict]]:
    """从《仅题目》PDF 按视觉坐标与左右分栏，按单元提取全部 1-20 题的 (zh, hints)。"""
    doc = fitz.open(QUESTIONS_PDF)
    is_v2 = False
    units: dict[str, dict[int, dict]] = {}
    cur_uid = None
    in_summary = False

    def _merge_spans_to_lines(spans: list[tuple[float, float, float, str]]) -> list[str]:
        if not spans:
            return []
        spans.sort(key=lambda t: (t[0], t[1]))
        rows = []
        cur_y = spans[0][0]
        cur_row = [spans[0]]
        for sp in spans[1:]:
            if abs(sp[0] - cur_y) <= 2.5:
                cur_row.append(sp)
            else:
                cur_row.sort(key=lambda t: t[1])
                rows.append("".join(t[3] for t in cur_row).strip())
                cur_y = sp[0]
                cur_row = [sp]
        if cur_row:
            cur_row.sort(key=lambda t: t[1])
            rows.append("".join(t[3] for t in cur_row).strip())
        return [r for r in rows if r]

    def consume_lines(uid: str, lines: list[str]):
        items = []
        cur_item = []
        for ln in lines:
            if Q_START_RE.match(ln):
                if cur_item:
                    items.append(_join_lines_smart(cur_item))
                cur_item = [ln]
            elif cur_item:
                cur_item.append(ln)
        if cur_item:
            items.append(_join_lines_smart(cur_item))

        for item in items:
            m = Q_START_RE.match(item)
            if not m:
                continue
            qnum = int(m.group(1))
            if not (1 <= qnum <= 25):
                continue
            stem, hint = split_stem_and_hint(item)
            if not stem:
                stem = m.group(2).strip()
                stem = re.sub(r"\s*B\s*站[·\-\s]*温州浪叶轩原创\s*", "", stem).strip()
                hint = ""
            # 清理题干末尾多余 '='（如 main-ep23-24 Q4 "这食物看起来很有食欲。="）
            stem = stem.rstrip("=＝ ").strip()
            if qnum not in units[uid]:
                units[uid][qnum] = {"zh": stem, "hints": hint}

    for page in doc:
        w = page.rect.width
        mid_x = w * 0.495
        d = page.get_text("dict")
        events = []
        for b in d["blocks"]:
            if b["type"] != 0:
                continue
            for ln in b["lines"]:
                txt = clean_text("".join(sp["text"] for sp in ln["spans"])).strip()
                if not txt:
                    continue
                y0 = ln["bbox"][1]
                if "习题v2.0" in txt or "习题 v2.0" in txt or "2.0 版" in txt:
                    events.append((y0, "v2", txt))
                elif EP_HEAD_RE.match(txt) and len(txt) < 75:
                    events.append((y0, "ep", txt))
                elif txt.startswith("部分要点总结"):
                    events.append((y0, "summary", txt))
                elif txt.startswith("习题：") or txt.startswith("习题:"):
                    events.append((y0, "ex_start", txt))
        events.sort(key=lambda t: t[0])

        segments = []
        seg_y = 0.0
        for y0, kind, txt in events:
            if cur_uid and not in_summary and y0 > seg_y + 1:
                segments.append((seg_y, y0 - 0.5, cur_uid))
            if kind == "v2":
                is_v2 = True
            elif kind == "ep":
                m = EP_HEAD_RE.match(txt)
                ep = re.sub(r"\s+", "", m.group(1))
                cur_uid = f"{'v2' if is_v2 else 'main'}-ep{ep}"
                units.setdefault(cur_uid, {})
                in_summary = False
            elif kind == "summary":
                in_summary = True
            elif kind == "ex_start":
                in_summary = False
            # ex_start 不再额外 +1.0，避免贴在“习题：”下沿的题号被切掉
            seg_y = y0 if kind == "ex_start" else y0 + 0.5
        if cur_uid and not in_summary:
            segments.append((seg_y, page.rect.height + 1.0, cur_uid))

        seg_spans = {i: ([], []) for i in range(len(segments))}
        for b in d["blocks"]:
            if b["type"] != 0:
                continue
            for ln in b["lines"]:
                full_txt = clean_text("".join(sp["text"] for sp in ln["spans"])).strip()
                if not full_txt:
                    continue
                if WATERMARK_LINE_RE.match(full_txt) or ANS_WATERMARK_RE.match(full_txt) or "英语学习Q" in full_txt:
                    continue
                if EP_HEAD_RE.match(full_txt) and len(full_txt) < 75:
                    continue
                if full_txt.startswith(("习题：", "习题:", "部分要点总结", "温馨提示", "“")):
                    continue
                for sp in ln["spans"]:
                    stxt = clean_text(sp["text"])
                    if not stxt.strip():
                        continue
                    sx0, sy0, sx1, sy1 = sp["bbox"]
                    if "温州浪叶轩" in stxt or "B站·" in stxt:
                        continue
                    if stxt.strip() in ("B", "站", "温", "州", "浪", "叶", "轩", "原", "创") and (sx1 - sx0) > 15:
                        continue
                    seg_idx = next((i for i, (z0, z1, _) in enumerate(segments) if z0 <= sy0 < z1), None)
                    if seg_idx is None:
                        continue
                    l_list, r_list = seg_spans[seg_idx]
                    cx = (sx0 + sx1) * 0.5
                    if sx0 < mid_x - 10 and sx1 > mid_x + 10 and re.search(r"[)）\]。？?！!]\s*\d{1,2}\s*[.．]", stxt):
                        parts = re.split(r"(?<=[)）\]。？?！!])\s*(?=\d{1,2}\s*[.．])", stxt, maxsplit=1)
                        if len(parts) == 2:
                            l_list.append((sy0, sx0, sx1, parts[0]))
                            r_list.append((sy0, mid_x + 1, sx1, parts[1]))
                            continue
                    if sx0 >= 280 and sx0 < mid_x and re.match(r"^(1[1-9]|2[0-9]|30)\s*[.．]?$", stxt.strip()):
                        r_list.append((sy0, sx0, sx1, stxt))
                    elif sx0 < mid_x and cx < mid_x:
                        l_list.append((sy0, sx0, sx1, stxt))
                    else:
                        r_list.append((sy0, sx0, sx1, stxt))

        for i, (_, _, uid) in enumerate(segments):
            l_list, r_list = seg_spans[i]
            if l_list:
                consume_lines(uid, _merge_spans_to_lines(l_list))
            if r_list:
                consume_lines(uid, _merge_spans_to_lines(r_list))

    return units


def parse_answers(q_by_unit: dict[str, dict[int, dict]]) -> list[dict]:
    """按视觉 (y0, x0) 坐标解析《仅答案与解析》PDF，分离标准答案汇总框与单题详细解析，并与《仅题目》精准对齐。"""
    doc = fitz.open(ANSWERS_PDF)
    units = []
    cur = None
    is_v2 = False

    in_ans_box = False
    left_box = []
    right_box = []
    cur_exp_qnum = None

    skip_phrases = [
        "B 站-温州浪叶轩原创",
        "B站-温州浪叶轩原创",
        "B站·温州浪叶轩原创",
        "温馨提示：",
    ]

    def flush_ans_box():
        nonlocal in_ans_box, left_box, right_box
        if not cur or not in_ans_box:
            in_ans_box = False
            left_box, right_box = [], []
            return
        def parse_col(lines):
            res = {}
            cn = None
            for _, _, _, txt in lines:
                m = Q_START_RE.match(txt)
                if m and 1 <= int(m.group(1)) <= 30:
                    cn = int(m.group(1))
                    res[cn] = m.group(2).strip()
                elif cn is not None:
                    res[cn] = (res[cn] + " " + txt).strip()
            return res
        cur["_ansBox"].update(parse_col(left_box))
        cur["_ansBox"].update(parse_col(right_box))
        in_ans_box = False
        left_box, right_box = [], []

    for pno, page in enumerate(doc, 1):
        mid_x = page.rect.width * 0.48
        vlines = _extract_visual_lines(page)
        for y0, x0, x1, line in vlines:
            if not line:
                continue
            if "习题v2.0" in line or "习题 v2.0" in line or "2.0 版" in line:
                is_v2 = True
                continue
            if ANS_WATERMARK_RE.match(line) or any(sp in line for sp in skip_phrases):
                continue
            if re.match(r"^“[基础中高阶].*语法.*”习题", line):
                continue

            m_ep = EP_HEAD_RE.match(line)
            if m_ep and len(line) < 75:
                flush_ans_box()
                ep_label = re.sub(r"\s+", "", m_ep.group(1))
                rest = m_ep.group(2).strip(" ：:")
                title = f"第{ep_label}期" + (f"：{rest}" if rest else "")
                stage = classify_stage(ep_label, is_v2)
                uid = f"{'v2' if is_v2 else 'main'}-ep{ep_label}"
                if cur:
                    units.append(cur)
                cur = {
                    "id": uid,
                    "epLabel": ep_label,
                    "title": title,
                    "stage": stage,
                    "stageName": stage_name(stage),
                    "isV2": is_v2,
                    "pageStart": pno,
                    "summaryLines": [],
                    "questions": [],
                    "_preamble": [],
                    "_ansBox": {},
                    "_expMap": {},
                    "_expMeta": {},
                }
                cur_exp_qnum = None
                continue

            if not cur:
                continue

            if "答案（移开黑块" in line or "答案(移开黑块" in line:
                in_ans_box = True
                left_box, right_box = [], []
                continue

            if line.startswith(("答案解析：", "答案解析:")):
                flush_ans_box()
                cur_exp_qnum = None
                continue

            # 兼容某些期没有写 "答案解析：" 直接开始 "1.中文=英文"
            if in_ans_box and re.match(r"^1\s*[.．、]\s*[\u4e00-\u9fff]", line):
                flush_ans_box()
                cur_exp_qnum = None

            if in_ans_box:
                if x0 < mid_x:
                    left_box.append((y0, x0, x1, line))
                else:
                    right_box.append((y0, x0, x1, line))
                continue

            # 解析区：严格判断是否是新题解析开头
            m_q = Q_START_RE.match(line)
            if m_q:
                qnum = int(m_q.group(1))
                content = m_q.group(2).strip()
                if 1 <= qnum <= 25 and not EXP_STEP_BLACKLIST_RE.match(content):
                    last_num = cur_exp_qnum or 0
                    if qnum > last_num:
                        zh_cand, en_cand = split_zh_en_relaxed(content)
                        ref_q = q_by_unit.get(cur["id"], {}).get(qnum)
                        ref_zh = ref_q["zh"] if ref_q else ""
                        zh_part_for_match = zh_cand or re.split(r"[=＝A-Za-z]", content, maxsplit=1)[0].strip()
                        sim = zh_match_score(zh_part_for_match, ref_zh) if ref_zh else 0.0
                        is_valid_start = (sim >= 0.45) or (bool(zh_cand and en_cand) and (not ref_zh or sim >= 0.25))
                        if is_valid_start:
                            cur_exp_qnum = qnum
                            cur["_expMap"].setdefault(qnum, [])
                            en_clean, extra_note = extract_clean_en_answer(en_cand) if en_cand else ("", "")
                            cur["_expMeta"][qnum] = {
                                "zh": (zh_cand or zh_part_for_match).strip(),
                                "en": en_clean,
                                "enRaw": (en_cand or "").strip(),
                            }
                            if extra_note:
                                cur["_expMap"][qnum].append(extra_note)
                            continue

            if cur_exp_qnum is not None:
                cur["_expMap"][cur_exp_qnum].append(line)
            else:
                cur["_preamble"].append(line)

    flush_ans_box()
    if cur:
        units.append(cur)

    # 组装最终每期 1..N 题目
    cleaned = []
    for u in units:
        uid = u["id"]
        q_ref = q_by_unit.get(uid, {})
        ans_box = u.pop("_ansBox")
        exp_map = u.pop("_expMap")
        exp_meta = u.pop("_expMeta")
        u["summaryLines"] = u.pop("_preamble")

        all_nums = sorted(set(q_ref.keys()) | set(ans_box.keys()) | set(exp_meta.keys()))
        if not all_nums:
            continue

        qs = []
        for n in all_nums:
            zh_q = (q_ref.get(n, {}).get("zh") or "").strip()
            zh_a = (exp_meta.get(n, {}).get("zh") or "").strip()
            zh = zh_q or zh_a

            en_box_raw = (ans_box.get(n) or "").strip()
            en_box, box_extra = extract_clean_en_answer(en_box_raw)
            en_exp = (exp_meta.get(n, {}).get("en") or "").strip()

            # 如果汇总框答案不完整（比如末尾被 PDF 栏宽截断，不含句末标点），而解析行里有更完整的续写，取更完整者
            en_final = en_box
            if not en_final:
                en_final = en_exp
            elif en_exp and len(en_exp) > len(en_final) + 3 and en_exp.lower().startswith(en_final.lower()[:18]):
                if not re.search(r"[.?!\"'”’]$", en_final):
                    en_final = en_exp

            exp_lines = list(exp_map.get(n, []))
            if box_extra:
                exp_lines.insert(0, box_extra)
            explanation = "\n".join(l for l in exp_lines if l).strip()

            qs.append({
                "number": n,
                "zh": zh,
                "en": en_final,
                "enRaw": en_box_raw or (exp_meta.get(n, {}).get("enRaw") or en_final),
                "hints": (q_ref.get(n, {}).get("hints") or "").strip(),
                "explanation": explanation,
            })

        u["questions"] = qs
        cleaned.append(u)

    return cleaned


POS_WORDS = {
    "adj", "adv", "vt", "vi", "n", "v", "prep", "conj", "pron", "art",
    "num", "int", "pl", "sing", "sb", "sth", "doing", "done", "to", "do",
    "be", "the", "a", "an", "of", "in", "on", "at", "for", "with", "and", "or",
}

SUMMARY_BLACKLIST_RE = re.compile(
    r"(名词单数|名词复数|限定词|动词地位|特殊情况|助动词|一般疑问句|特殊疑问句|例如|比如|备注|温馨提示|也就是说|默认|此时|注意：|其中：|简称|本质)"
)

def norm_zh(s: str) -> str:
    return re.sub(r"[\s，。！？；：、,.!?;:\"'“”‘’()（）\[\]—–\-]", "", s or "").lower()


IRREG_MAP = {
    "go": ["went", "gone"],
    "come": ["came", "come"],
    "eat": ["ate", "eaten"],
    "see": ["saw", "seen"],
    "buy": ["bought"],
    "bring": ["brought"],
    "catch": ["caught"],
    "teach": ["taught"],
    "think": ["thought"],
    "find": ["found"],
    "make": ["made"],
    "take": ["took", "taken"],
    "give": ["gave", "given"],
    "write": ["wrote", "written"],
    "speak": ["spoke", "spoken"],
    "break": ["broke", "broken"],
    "know": ["knew", "known"],
    "fly": ["flew", "flown"],
    "wear": ["wore", "worn"],
    "run": ["ran", "run"],
    "sing": ["sang", "sung"],
    "drink": ["drank", "drunk"],
    "swim": ["swam", "swum"],
    "sleep": ["slept"],
    "leave": ["left"],
    "meet": ["met"],
    "keep": ["kept"],
    "feel": ["felt"],
    "tell": ["told"],
    "sell": ["sold"],
    "say": ["said"],
    "pay": ["paid"],
    "hear": ["heard"],
    "read": ["read"],
    "begin": ["began", "begun"],
    "choose": ["chose", "chosen"],
    "drive": ["drove", "driven"],
    "steal": ["stole", "stolen"],
    "fall": ["fell", "fallen"],
    "grow": ["grew", "grown"],
    "show": ["showed", "shown"],
    "throw": ["threw", "thrown"],
    "draw": ["drew", "drawn"],
    "bite": ["bit", "bitten"],
    "hide": ["hid", "hidden"],
    "forget": ["forgot", "forgotten"],
    "freeze": ["froze", "frozen"],
    "wake": ["woke", "woken"],
    "tear": ["tore", "torn"],
    "do": ["did", "done"],
    "be": ["am", "is", "are", "was", "were", "been"],
    "have": ["has", "had"],
    "lie": ["lay", "lain", "lying"],
    "person": ["people"],
    "child": ["children"],
    "man": ["men"],
    "woman": ["women"],
    "tooth": ["teeth"],
}

HINT_SIGNAL_RE = re.compile(
    r"(=|\[(vt|vi|adj|adv|n|v|prep)|单复数|不可数|强制用|注意|题目中的括号)"
)

PURE_ZH_HINT_KEYS = (
    "单复数同型", "注意时态", "不可数", "省略", "虚拟", "倒装", "强调", "强制用", "注意",
)

WATERMARK_LINE_RE = re.compile(r"^(?:B\s*站[·\-\s]*)?温州浪叶轩原创$|^[B站温州浪叶轩原创]$")


def extract_content_en_words(hint: str) -> list[str]:
    # 保留方括号中的英文词形变化（如 [went/gone]、[heard/heard]），仅靠 POS_WORDS 过滤词性缩写
    words = re.findall(r"[A-Za-z]+", (hint or "").lower())
    return [w for w in words if len(w) >= 2 and w not in POS_WORDS]


def hint_matches_en(hint: str, en_answer: str) -> bool:
    en_low = (en_answer or "").lower()
    en_words = set(re.findall(r"[a-z]+", en_low))
    if any(k in hint for k in PURE_ZH_HINT_KEYS):
        return True
    h_words = extract_content_en_words(hint)
    if not h_words:
        return False
    for hw in h_words:
        if hw in en_words:
            return True
        # 兼容词形变化（如 likes/like, went/go, buying/buy, boxes/box）
        stem = hw[:4] if len(hw) >= 5 else hw[:3]
        if len(stem) >= 3 and any(ew.startswith(stem) or hw.startswith(ew[:4]) for ew in en_words if len(ew) >= 3):
            return True
        # 不规则动词与复数映射（支持过去式/过去分词列表）
        if hw in IRREG_MAP and any(v in en_words for v in IRREG_MAP[hw]):
            return True
        if any(hw in vals and (k in en_words or any(v in en_words for v in vals)) for k, vals in IRREG_MAP.items()):
            return True
    return False


def zh_match_score(stem_zh: str, target_zh: str) -> float:
    a = norm_zh(stem_zh)
    b = norm_zh(target_zh)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if (a in b or b in a) and (min(len(a), len(b)) / max(len(a), len(b)) >= 0.72):
        return 0.92
    # 字符多重集近似度
    from collections import Counter
    ca, cb = Counter(a), Counter(b)
    inter = sum((ca & cb).values())
    union = sum((ca | cb).values())
    return inter / union if union else 0.0


def _join_lines_smart(lines: list[str]) -> str:
    """拼接同一道题的跨行文本：去掉中文之间多余空格，保留英文单词间空格。"""
    if not lines:
        return ""
    out = lines[0].strip()
    for raw in lines[1:]:
        nxt = raw.strip()
        if not nxt:
            continue
        prev_ch = out[-1] if out else ""
        next_ch = nxt[0]
        if (
            re.match(r"[\u4e00-\u9fff，。！？；：、（）\[\]]", prev_ch)
            and re.match(r"[\u4e00-\u9fff，。！？；：、=）\]（\[]", next_ch)
        ):
            out += nxt
        elif prev_ch in "=/[（(" or next_ch in "=/)]），。！？；：、":
            out += nxt
        else:
            out += " " + nxt
    return re.sub(r"\s+", " ", out).strip()


def _clean_hint_text(hint: str) -> str:
    s = re.sub(r"\s+", " ", hint or "").strip()
    # 去掉末尾多余句号
    s = s.rstrip("。.")
    # 去掉末尾多余的孤立右圆括号/右方括号（保持内部成对括号完整）
    while s.endswith(("）", ")", "]")):
        if s.endswith(("）", ")")):
            depth = 0
            unbalanced = False
            for ch in s:
                if ch in "（(":
                    depth += 1
                elif ch in "）)":
                    depth -= 1
                    if depth < 0:
                        unbalanced = True
                        break
            if unbalanced or depth < 0:
                s = s[:-1].rstrip()
                continue
        if s.endswith("]"):
            depth = 0
            unbalanced = False
            for ch in s:
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth < 0:
                        unbalanced = True
                        break
            if unbalanced or depth < 0:
                s = s[:-1].rstrip()
                continue
        break
    s = s.strip(" ，,；;")
    # 修复极少数水印单字夹在开头
    s = re.sub(r"^(?:[B站浪轩原创]+)\s+", "", s)
    return s.strip()


def split_stem_and_hint(item_text: str) -> tuple[str, str]:
    """把一道完整的单题文本拆分为 (中文题干, 生词/作答提示)。兼容题干含括号、括号混用及漏打右括号。"""
    s = re.sub(r"^(\d{1,2})\s*[.．、]\s*", "", item_text.strip())
    if not s:
        return "", ""

    open_chars = {"（", "(", "["}
    close_map = {"（": "）", "(": ")", "[": "]"}
    all_closes = {"）", ")", "]"}

    n = len(s)
    hint_start = -1
    hint_end = n
    i = 0
    while i < n:
        ch = s[i]
        if ch in open_chars:
            # 找到这个左括号对应的闭合右括号（如果有的话）
            depth = 1
            j = i + 1
            while j < n and depth > 0:
                if s[j] in open_chars:
                    depth += 1
                elif s[j] in all_closes:
                    depth -= 1
                j += 1
            if depth == 0:
                inner = s[i + 1 : j - 1]
                tail = s[j:].strip()
                # 如果这个括号内部不含任何提示信号，且后面还有中文正文和后续括号，则视为题干内嵌括号，跳过继续找
                has_later_bracket = any(c in tail for c in ("（", "(", "["))
                has_tail_zh = bool(re.search(r"[\u4e00-\u9fff]", tail))
                if not HINT_SIGNAL_RE.search(inner) and has_tail_zh and has_later_bracket:
                    i = j
                    continue
                # 如果这个括号本身包含提示信号，就是生词提示起点，严格截取到对应闭合括号
                if HINT_SIGNAL_RE.search(inner):
                    hint_start = i
                    hint_end = j - 1
                    break
                # 不含提示信号但也没有后续括号，直接放弃
                i = j
                continue
            else:
                # 未闭合：检查从这里到末尾是否包含提示信号（如漏打最外层右括号）
                rest = s[i + 1 :]
                if HINT_SIGNAL_RE.search(rest):
                    hint_start = i
                    hint_end = n
                break
        i += 1

    if hint_start < 0:
        return "", ""

    stem = s[:hint_start].strip().rstrip("。？?！!;；")
    raw_hint = s[hint_start + 1 : hint_end].strip()
    hint = _clean_hint_text(raw_hint)
    # 兜底清理水印残留
    hint = re.sub(r"\s*B\s*站[·\-\s]*温州浪叶轩原创\s*", "", hint).strip()
    if not stem or not hint:
        return "", ""
    return stem, hint


def _extract_page_question_zones(page) -> list[tuple[float, float]]:
    """根据 '第X期' 与 '部分要点总结' 的 y 坐标切分出当前页的题目区域 (y_min, y_max)。"""
    d = page.get_text("dict")
    events = []  # (y0, kind)
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for line in b["lines"]:
            txt = "".join(sp["text"] for sp in line["spans"]).strip()
            if not txt:
                continue
            y0 = line["bbox"][1]
            if EP_HEAD_RE.match(txt) and len(txt) < 75:
                events.append((y0, "ep"))
            elif txt.startswith("部分要点总结"):
                events.append((y0, "summary"))
            elif txt.startswith("习题：") or txt.startswith("习题:"):
                events.append((y0, "ex_start"))
    events.sort()
    # 默认页面顶部延续上一页的题目区（除非一开头就是 '部分要点总结'）
    zones = []
    cur_start = 0.0
    in_q = True
    for y0, kind in events:
        if kind == "summary":
            if in_q and y0 > cur_start:
                zones.append((cur_start, y0 - 1.0))
            in_q = False
        elif kind in ("ex_start", "ep"):
            if not in_q:
                cur_start = y0
                in_q = True
            elif kind == "ep" and y0 > cur_start + 5:
                # 连续两期之间没有 summary 的情况，保持在题目区
                pass
    if in_q:
        zones.append((cur_start, page.rect.height + 1.0))
    return zones


def extract_hint_candidates_from_questions_pdf() -> list[tuple[str, str]]:
    """从《仅题目》PDF 按坐标严格分栏提取所有可靠的 (中文题干, 生词提示) 候选对。"""
    doc = fitz.open(QUESTIONS_PDF)
    candidates = []
    seen = set()

    def consume_stream(lines: list[str]):
        items = []
        cur = []
        for ln in lines:
            if Q_START_RE.match(ln):
                if cur:
                    items.append(_join_lines_smart(cur))
                cur = [ln]
            elif cur:
                cur.append(ln)
        if cur:
            items.append(_join_lines_smart(cur))

        for item in items:
            stem, hint = split_stem_and_hint(item)
            if not stem or not hint:
                continue
            if not re.search(r"[\u4e00-\u9fff]", stem):
                continue
            if SUMMARY_BLACKLIST_RE.search(stem):
                continue
            if not HINT_SIGNAL_RE.search(hint):
                continue
            if any(bad in hint for bad in ("特殊情况加", "可理解为", "详见", "非全面", "英语无量词", "具体请看")):
                continue
            if len(hint) > 260 or len(stem) > 90:
                continue
            k = (norm_zh(stem), hint)
            if k not in seen:
                seen.add(k)
                candidates.append((stem, hint))

    def _merge_spans_to_lines(spans: list[tuple[float, float, float, str]]) -> list[str]:
        """将同一栏的 spans 按垂直位置 y 聚合成行，行内按 x 升序拼接。"""
        if not spans:
            return []
        spans.sort(key=lambda t: (t[0], t[1]))
        rows = []
        cur_y = spans[0][0]
        cur_row = [spans[0]]
        for sp in spans[1:]:
            if abs(sp[0] - cur_y) <= 2.5:
                cur_row.append(sp)
            else:
                cur_row.sort(key=lambda t: t[1])
                rows.append("".join(t[3] for t in cur_row).strip())
                cur_y = sp[0]
                cur_row = [sp]
        if cur_row:
            cur_row.sort(key=lambda t: t[1])
            rows.append("".join(t[3] for t in cur_row).strip())
        return [r for r in rows if r]

    for page in doc:
        w = page.rect.width
        mid_x = w * 0.495
        zones = _extract_page_question_zones(page)
        d = page.get_text("dict")
        left_spans, right_spans = [], []
        for b in d["blocks"]:
            if b["type"] != 0:
                continue
            for line in b["lines"]:
                # 整行级标题/水印过滤
                full_line_txt = clean_text("".join(sp["text"] for sp in line["spans"])).strip()
                if not full_line_txt:
                    continue
                if WATERMARK_LINE_RE.match(full_line_txt):
                    continue
                if EP_HEAD_RE.match(full_line_txt) and len(full_line_txt) < 75:
                    continue
                if full_line_txt.startswith("习题：") or full_line_txt.startswith("习题:") or full_line_txt.startswith("部分要点总结"):
                    continue
                if "习题" in full_line_txt and "附详细解析" in full_line_txt:
                    continue
                # span 级严格分栏（彻底消除左右两栏合并在同一 line 对象时的粘连）
                for sp in line["spans"]:
                    stxt = clean_text(sp["text"])
                    if not stxt.strip():
                        continue
                    sx0, sy0, sx1, sy1 = sp["bbox"]
                    # 忽略跨中线的超宽单行标题或页眉噪声
                    if stxt.strip() in ("B", "站", "温", "州", "浪", "叶", "轩", "原", "创") and (sx1 - sx0) > 15:
                        continue
                    if not any(z0 <= sy0 < z1 for z0, z1 in zones):
                        continue
                    # 确定当前 span 所属 zone，防止同一栏跨要点总结区拼在一起
                    zid = next((idx for idx, (z0, z1) in enumerate(zones) if z0 <= sy0 < z1), 0)
                    # 用字符中点分栏，避免标点略微越过中线
                    cx = (sx0 + sx1) * 0.5
                    # 如果一个 span 内部同时横跨了左栏和右栏（极少见），按文本里的 "）\s*\d{1,2}\." 做硬切
                    if sx0 < mid_x - 10 and sx1 > mid_x + 10 and re.search(r"[)）\]]\s*\d{1,2}\s*[.．]", stxt):
                        parts = re.split(r"(?<=[)）\]])\s*(?=\d{1,2}\s*[.．])", stxt, maxsplit=1)
                        if len(parts) == 2:
                            left_spans.append((zid, sy0, sx0, sx1, parts[0]))
                            right_spans.append((zid, sy0, mid_x + 1, sx1, parts[1]))
                            continue
                    if "温州浪叶轩" in stxt or "B站·" in stxt:
                        continue
                    if sx0 >= 280 and sx0 < mid_x and re.match(r"^(1[1-9]|2[0-9]|30)\s*[.．]?$", stxt.strip()):
                        right_spans.append((zid, sy0, sx0, sx1, stxt))
                    elif sx0 < mid_x and cx < mid_x:
                        left_spans.append((zid, sy0, sx0, sx1, stxt))
                    else:
                        right_spans.append((zid, sy0, sx0, sx1, stxt))

        # 按 zone 逐栏消费
        for zid in range(len(zones)):
            l_zone = [(y0, x0, x1, t) for (z, y0, x0, x1, t) in left_spans if z == zid]
            r_zone = [(y0, x0, x1, t) for (z, y0, x0, x1, t) in right_spans if z == zid]
            if l_zone:
                consume_stream(_merge_spans_to_lines(l_zone))
            if r_zone:
                consume_stream(_merge_spans_to_lines(r_zone))

    return candidates


def match_best_hint(q_zh: str, q_en: str, candidates: list[tuple[str, str]]) -> str:
    best_hint = ""
    best_score = 0.0
    for stem, hint in candidates:
        sc = zh_match_score(stem, q_zh)
        if sc < 0.78:
            continue
        if not hint_matches_en(hint, q_en):
            continue
        # 稍微偏向更完整的提示
        score = sc + min(len(hint), 80) * 0.0005
        if score > best_score:
            best_score = score
            best_hint = hint
    return best_hint


def extract_unit_summaries_from_questions() -> dict:
    """专门提取每期 '习题：' 到 '1.' 之间的部分要点总结文本"""
    doc = fitz.open(QUESTIONS_PDF)
    is_v2 = False
    cur_key = None
    in_summary = False
    summaries = {}
    for page in doc:
        txt = clean_text(page.get_text("text"))
        for raw in txt.splitlines():
            s = raw.strip()
            if not s:
                continue
            if "习题v2.0" in s or "习题 v2.0" in s or "2.0 版" in s:
                is_v2 = True
                continue
            m_ep = EP_HEAD_RE.match(s)
            if m_ep and len(s) < 75:
                ep_label = re.sub(r"\s+", "", m_ep.group(1))
                cur_key = f"{'v2' if is_v2 else 'main'}-ep{ep_label}"
                summaries.setdefault(cur_key, [])
                in_summary = False
                continue
            if not cur_key:
                continue
            if s.startswith("部分要点总结"):
                in_summary = True
                continue
            if re.match(r"^1\s*[.．]\s*[\u4e00-\u9fff]", s) and ("=" in s or "（" in s or "(" in s) and len(s) < 80:
                in_summary = False
                continue
            if in_summary:
                if s.startswith("B 站-温州浪叶轩") or s.startswith("习题："):
                    continue
                summaries[cur_key].append(s)
    return summaries


def attach_related_note_id(ep_label: str, notes: list[dict]) -> str:
    n = ep_num_sort_key(ep_label)
    for ch in notes:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", ch["epLabel"])]
        if not nums:
            continue
        lo = nums[0]
        hi = nums[-1] if len(nums) > 1 else lo
        if lo - 0.1 <= n <= hi + 0.9:
            return ch["id"]
    return notes[0]["id"] if notes else ""


def main():
    notes = parse_notes()
    q_by_unit = extract_questions_by_unit_from_questions_pdf()
    units = parse_answers(q_by_unit)
    hint_candidates = extract_hint_candidates_from_questions_pdf()
    summaries_map = extract_unit_summaries_from_questions()

    total_q = 0
    with_en = 0
    with_exp = 0
    with_hint = 0
    main_q = 0
    v2_q = 0
    mismatch_warnings = 0

    for u in units:
        u["relatedNoteId"] = attach_related_note_id(u["epLabel"], notes)
        s_lines = summaries_map.get(u["id"], [])
        if s_lines:
            u["summary"] = "\n".join(s_lines[:40])
        elif u.get("summaryLines"):
            u["summary"] = "\n".join(u["summaryLines"][:30])
        else:
            u["summary"] = ""
        u.pop("summaryLines", None)

        for q in u["questions"]:
            total_q += 1
            if u["isV2"]:
                v2_q += 1
            else:
                main_q += 1
            if q["en"]:
                with_en += 1
            if q["explanation"]:
                with_exp += 1
            direct_hint = (q.get("hints") or "").strip()
            if direct_hint and hint_matches_en(direct_hint, q["en"]):
                q["hints"] = direct_hint
                with_hint += 1
            else:
                hint = match_best_hint(q["zh"], q["en"], hint_candidates)
                if hint:
                    if not hint_matches_en(hint, q["en"]):
                        mismatch_warnings += 1
                        q["hints"] = ""
                    else:
                        q["hints"] = hint
                        with_hint += 1
                else:
                    q["hints"] = ""

    notes_path = OUT_DIR / "notes.json"
    ex_path = OUT_DIR / "exercises.json"
    notes_path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
    ex_path.write_text(json.dumps({
        "meta": {
            "source": "B站-温州浪叶轩 主语法1-50期完整版 + v2.0基础附加题",
            "totalUnits": len(units),
            "totalQuestions": total_q,
            "mainQuestions": main_q,
            "v2Questions": v2_q,
            "withAnswer": with_en,
            "withExplanation": with_exp,
            "withHint": with_hint,
        },
        "units": units,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== PARSE REPORT ===")
    print(f"Hint candidates extracted: {len(hint_candidates)}")
    print(f"Notes chapters: {len(notes)} | sections: {sum(len(c['sections']) for c in notes)}")
    print(f"Exercise units: {len(units)} (main={sum(1 for u in units if not u['isV2'])}, v2={sum(1 for u in units if u['isV2'])})")
    print(f"Total questions: {total_q} (main={main_q}, v2={v2_q})")
    print(f"With EN answer: {with_en} ({with_en/max(1,total_q)*100:.1f}%)")
    print(f"With explanation: {with_exp} ({with_exp/max(1,total_q)*100:.1f}%)")
    print(f"With verified vocab hint: {with_hint} ({with_hint/max(1,total_q)*100:.1f}%)")
    print(f"Mismatch warnings: {mismatch_warnings}")

    print("\n=== CHECK EP1-EP3 ===")
    for uid in ["main-ep1", "main-ep2", "main-ep3"]:
        u = next((x for x in units if x["id"] == uid), None)
        if not u:
            continue
        print(f"--- {uid} ---")
        for q in u["questions"][:10]:
            print(f"  Q{q['number']:2d}: {q['zh']} => {q['en']} | HINT: {q['hints']}")


if __name__ == "__main__":
    main()
