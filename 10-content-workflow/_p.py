import pathlib, re
p = pathlib.Path(r"E:\ai-career\10-content-workflow\eval.py")
s = p.read_text(encoding="utf-8")
s = s.replace('"topic": "AI 提效工作流"', '"topic": "AI 提效工具"')
s = s.replace('"compare_with": "手动做表格"', '"compare_with": "手动做表格"')
p.write_text(s, encoding="utf-8")
print("patched")
