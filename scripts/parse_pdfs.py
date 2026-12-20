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
    """尽量提取干净的英文标准答案，把尾部多余中文说明拆出来"""
    s = en_raw.strip()
    extra = ""
    # 如果包含 "或" 隔开两个英文句，保留完整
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


def parse_answers() -> list[dict]:
    doc = fitz.open(ANSWERS_PDF)
    units = []
    cur = None
    is_v2 = False

    skip_phrases = [
        "答案（移开黑块即可看到答案）",
        "答案解析：",
        "答案解析:",
        "B 站-温州浪叶轩原创",
        "B站-温州浪叶轩原创",
        "温馨提示：",
    ]

    for pno, page in enumerate(doc, 1):
        txt = clean_text(page.get_text("text"))
        for raw in txt.splitlines():
            line = raw.strip()
            if not line:
                continue
            if "习题v2.0" in line or "习题 v2.0" in line or "2.0 版" in line:
                is_v2 = True
                continue
            if any(sp in line for sp in skip_phrases):
                continue
            if re.match(r"^“[基础中高阶].*语法.*”习题", line):
                continue

            m_ep = EP_HEAD_RE.match(line)
            if m_ep and len(line) < 75:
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
                }
                continue

            if not cur:
                continue

            m_q = Q_START_RE.match(line)
            if m_q:
                qnum = int(m_q.group(1))
                content = m_q.group(2).strip()
                zh, en_raw = split_zh_en(content, is_question_line=True)
                # 兼容有些题号换行后再写 "=英文" 的情况
                if zh and en_raw:
                    # 题号递增校验（避免把解析里的 "1.xxx=yyy" 误当作新题）
                    last_num = cur["questions"][-1]["number"] if cur["questions"] else 0
                    if qnum >= 1 and qnum <= 60 and (last_num == 0 or (qnum >= last_num - 1 and qnum <= last_num + 15) or qnum == last_num + 1):
                        en_clean, extra_note = extract_clean_en_answer(en_raw)
                        # 检查是否是紧跟在上一题解析里面的同类小列表（比如同一题号重复且英文很短）
                        if cur["questions"] and qnum == last_num and len(en_clean.split()) < 3:
                            cur["questions"][-1]["explanationLines"].append(line)
                        else:
                            cur["questions"].append({
                                "number": qnum,
                                "zh": zh.strip(),
                                "en": en_clean,
                                "enRaw": en_raw,
                                "hints": "",
                                "explanationLines": [extra_note] if extra_note else [],
                            })
                        continue
                # 没包含 '=' 但可能是 "1.中文句子" 形式（极少数）
                if not cur["questions"] and re.search(r"[\u4e00-\u9fff]", content) and qnum == 1:
                    cur["questions"].append({
                        "number": qnum,
                        "zh": content,
                        "en": "",
                        "enRaw": "",
                        "hints": "",
                        "explanationLines": [],
                    })
                    continue

            if cur["questions"]:
                q = cur["questions"][-1]
                # 如果上一题答案还是空的，尝试用当前行补齐英文答案
                if not q["en"] and "=" in line:
                    _, en_raw = split_zh_en(q["zh"] + "=" + line.lstrip("= "))
                    if en_raw:
                        en_clean, extra_note = extract_clean_en_answer(en_raw)
                        q["en"] = en_clean
                        q["enRaw"] = en_raw
                        if extra_note:
                            q["explanationLines"].append(extra_note)
                        continue
                q["explanationLines"].append(line)
            else:
                cur["_preamble"].append(line)

    if cur:
        units.append(cur)

    # 后处理：合并 explanation，清理无题单元
    cleaned = []
    for u in units:
        if not u["questions"]:
            continue
        u["summaryLines"] = u.pop("_preamble")
        # 过滤掉明显解析里混进来的短行重复题号，只保留每期合理顺序
        seen = set()
        dedup_q = []
        for q in u["questions"]:
            q["explanation"] = "\n".join(l for l in q.pop("explanationLines") if l).strip()
            # 同一期内如果题号重复，把后一条合并为前一条的解析（除非前一条没有英文答案）
            if q["number"] in seen:
                prev = next((x for x in dedup_q if x["number"] == q["number"]), None)
                if prev:
                    if not prev["en"] and q["en"]:
                        prev["en"] = q["en"]
                        prev["enRaw"] = q["enRaw"]
                    extra = f"{q['zh']}={q['enRaw']}\n{q['explanation']}".strip()
                    prev["explanation"] = (prev["explanation"] + "\n" + extra).strip()
                continue
            seen.add(q["number"])
            dedup_q.append(q)
        u["questions"] = dedup_q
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


def extract_content_en_words(hint: str) -> list[str]:
    cleaned = re.sub(r"\[[^\]]*\]", " ", hint)
    words = re.findall(r"[A-Za-z]+", cleaned.lower())
    return [w for w in words if len(w) >= 2 and w not in POS_WORDS]


def hint_matches_en(hint: str, en_answer: str) -> bool:
    en_low = (en_answer or "").lower()
    en_words = set(re.findall(r"[a-z]+", en_low))
    if any(k in hint for k in ("单复数同型", "注意时态", "不可数", "省略", "虚拟", "倒装", "强调")):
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
        # 常见不规则动词映射
        irreg = {
            "go": "went", "come": "came", "eat": "ate", "see": "saw",
            "buy": "bought", "bring": "brought", "catch": "caught", "teach": "taught",
            "think": "thought", "find": "found", "make": "made", "take": "took",
            "give": "gave", "write": "wrote", "speak": "spoke", "break": "broke",
            "know": "knew", "fly": "flew", "wear": "wore", "run": "ran",
            "sing": "sang", "drink": "drank", "swim": "swam", "sleep": "slept",
            "leave": "left", "meet": "met", "keep": "kept", "feel": "felt",
            "tell": "told", "sell": "sold", "say": "said", "pay": "paid",
            "hear": "heard", "read": "read", "write": "written", "person": "people",
            "child": "children", "man": "men", "woman": "women", "tooth": "teeth",
        }
        if hw in irreg and irreg[hw] in en_words:
            return True
        if any(v == hw and k in en_words for k, v in irreg.items()):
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


def extract_hint_candidates_from_questions_pdf() -> list[tuple[str, str]]:
    """从《仅题目》PDF 全量提取所有可靠的 (中文题干, 括号生词提示) 候选对，不做盲目期号绑定"""
    doc = fitz.open(QUESTIONS_PDF)
    candidates = []
    seen = set()

    def scan_text(txt: str):
        # 匹配形如 "1.她穿着她的裙子（穿=wear，裙子=skirt）"
        # 允许括号内嵌套一层小括号/方括号
        pattern = re.compile(
            r"(?:^|(?<=\s)|(?<=。)|(?<=[)）]))(\d{1,2})\s*[.．]\s*([^0-9\n=]{2,90}?)[（(]([^()（）]*?(?:[（(][^()（）]*[)）][^()（）]*)*)[)）]"
        )
        for m in pattern.finditer(txt):
            stem = re.sub(r"\s+", "", m.group(2)).strip("。？?！!")
            hint = re.sub(r"\s+", " ", m.group(3)).strip()
            if not stem or not hint:
                continue
            if not re.search(r"[\u4e00-\u9fff]", stem):
                continue
            if SUMMARY_BLACKLIST_RE.search(stem):
                continue
            if "=" not in hint and not re.search(r"\[(vt|vi|adj|adv|n|v|prep)", hint) and "单复数" not in hint and "注意" not in hint:
                continue
            if any(bad in hint for bad in ("特殊情况加", "可理解为", "详见", "非全面", "英语无量词", "具体请看")):
                continue
            if len(hint) > 200 or len(stem) > 70:
                continue
            k = (norm_zh(stem), hint)
            if k not in seen:
                seen.add(k)
                candidates.append((stem, hint))

    for page in doc:
        blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
        # 逐块扫描（单栏/左右栏文本各自独立，彻底杜绝跨栏串行）
        for b in blocks:
            txt = clean_text(b[4])
            # 按行保留空白，允许题干与括号之间换行，但不跨两道题
            merged = re.sub(r"\n+", " ", txt)
            scan_text(merged)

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
    units = parse_answers()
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
