import pathlib
p = pathlib.Path(r"E:\ai-career\resume\build_resumes.py")
s = p.read_text(encoding="utf-8")
pairs = [
    ('"2025.12 – 2026.02"', '"2026.01 – 2026.03"'),          # 字节
    ('"2025.09 – 2025.11"', '"2025.09 – 2025.12"'),          # 好未来
    ('"2024.07–2024.09 / 2026.03–2026.05"', '"2024.07–2024.09 / 2026.04–2026.06"'),  # 法院
]
for old, new in pairs:
    n = s.count(old)
    s = s.replace(old, new)
    print(f"{old} -> {new}  ({n} 处)")
p.write_text(s, encoding="utf-8")
