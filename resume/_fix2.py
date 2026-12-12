import pathlib
p = pathlib.Path(r"E:\ai-career\resume\build_resumes.py")
s = p.read_text(encoding="utf-8")
a = s.count('"2024.09 – 2025.09"')
b = s.count('"2024.07 – 2026.02"')
s = s.replace('"2024.09 – 2025.09"', '"2024.09 – 2025.06"')
s = s.replace('"2024.07 – 2026.02"', '"2024.07–2024.09 / 2025.12–2026.02"')
p.write_text(s, encoding="utf-8")
print(f"记者团 {a} 处，律所法院合并行 {b} 处")
