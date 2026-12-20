import fitz
import re

base = r"C:\Users\ncs54\Desktop\温州浪叶轩-主语法1-50期"

print("=== NOTES HEADINGS ===")
doc_n = fitz.open(base + r"\主语法笔记总结1-50完整版.pdf")
print("Notes pages:", len(doc_n))
for i, page in enumerate(doc_n):
    txt = page.get_text()
    for line in txt.splitlines():
        s = line.strip()
        if re.match(r"^(“.*语法.*”|第\s*\d|补充|一、|二、|三、|四、)", s) or "B 站-温州浪叶轩" in s:
            if len(s) < 70:
                print(f"P{i+1}: {s}")

print("\n=== ANSWER PDF EPISODE HEADINGS ===")
doc_a = fitz.open(base + r"\主语法完整习题_仅答案与解析1-50期.pdf")
print("Answer pages:", len(doc_a))
ep_re = re.compile(r"^第\s*\d+(\.\d+)?\s*([-—–~至]\s*\d+(\.\d+)?)?\s*期.*")
for i, page in enumerate(doc_a):
    for line in page.get_text().splitlines():
        s = line.strip()
        if ep_re.match(s) and len(s) < 80:
            print(f"P{i+1}: {s}")
        elif ("2.0" in s or "附加题" in s or "v2.0" in s.lower() or "篇" in s) and len(s) < 60:
            if any(k in s for k in ["语法", "第", "版", "附加", "B 站"]):
                print(f"P{i+1} [MARK]: {s}")
