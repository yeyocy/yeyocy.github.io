import sys, json
sys.path.insert(0, r"E:\ai-career\10-content-workflow")
from cw.generate import generate

print("=== A. 信息不全（只给主题+人群+痛点）===")
r = generate("AI 备考工具", "考研党", ["复习没重点", "资料太散"], "xhs")
print(json.dumps(r["summary"], ensure_ascii=False))
for it in r["items"]:
    m = f" 缺:{it['missing_context']}" if it["missing_context"] else ""
    print(f"[{it['score_card']['score']}/6] {it['structure_name']} | {it['title']} ({it['title_len']}字){m}")

print()
print("=== B. 信息齐全 ===")
r2 = generate("AI 备考工具", "考研党", ["复习没重点", "资料太散"], "xhs",
              compare_with="传统纸质笔记", misconception="以为刷题量决定分数",
              result="把复习时间从 6 小时压到 3 小时")
print(json.dumps(r2["summary"], ensure_ascii=False))
for it in r2["items"]:
    print(f"[{it['score_card']['score']}/6] {it['structure_name']} | {it['title']}")
    print(f"    钩子：{it['hook']}")
