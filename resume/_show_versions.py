import re, pathlib, json
s = pathlib.Path(r"E:\ai-career\resume\build_resumes.py").read_text(encoding="utf-8")
# 抓每个版本的 projects 里的 org
blocks = re.split(r'\n    "(v\d_\w+)": \{', s)
for i in range(1, len(blocks), 2):
    key = blocks[i]
    body = blocks[i+1]
    orgs = re.findall(r'"org": "([^"]+)"', body)
    title = re.search(r'"title": "([^"]+)"', body)
    target = re.search(r'"target": "([^"]+)"', body)
    print(f"### {key}  ({title.group(1) if title else ''})")
    print(f"    {target.group(1) if target else ''}")
    for o in orgs:
        print(f"    - {o}")
    print()
