import pathlib
p = pathlib.Path(r"E:\ai-career\resume\build_resumes.py")
s = p.read_text(encoding="utf-8")
n1 = s.count('"date": "TODO"')
n2 = s.count('"2025.09 – 2025.12"')
s = s.replace('"date": "TODO"', '"date": "2024.12 – 2025.02"')
s = s.replace('"2025.09 – 2025.12"', '"2025.09 – 2025.11"')
p.write_text(s, encoding="utf-8")
print(f"替换字节时间 {n1} 处，高途时间 {n2} 处")
