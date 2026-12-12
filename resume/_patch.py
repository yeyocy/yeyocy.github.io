import pathlib, re
p = pathlib.Path(r"E:\ai-career\resume\build_resumes.py")
s = p.read_text(encoding="utf-8")

# 1) 加自适应字号：每个版本可配 fs
s = s.replace(
    '''    parts = [
        "<!doctype html><html lang=\\"zh-CN\\"><head><meta charset=\\"utf-8\\">",
        f"<title>李成业 - {v['title']} - 简历</title><style>{CSS}</style></head><body>",''',
    '''    fs = v.get("fs", "9.7pt")
    css = CSS.replace("font-size: 9.7pt", f"font-size: {fs}")
    parts = [
        "<!doctype html><html lang=\\"zh-CN\\"><head><meta charset=\\"utf-8\\">",
        f"<title>李成业 - {v['title']} - 简历</title><style>{css}</style></head><body>",'''
)

# 2) 内容较少的版本放大字号
for key, fs in [("v4_ec_ops", "10.5pt"), ("v5_ec_content", "10.5pt"), ("v6_ops_strategy", "10.4pt")]:
    s = s.replace(f'''    "{key}": {{
        "title"''', f'''    "{key}": {{
        "fs": "{fs}",
        "title"''')

p.write_text(s, encoding="utf-8")
print("patched build_resumes.py")
