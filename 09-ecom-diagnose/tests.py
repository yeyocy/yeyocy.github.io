"""自测：覆盖三类检查的关键分支。运行 `python tests.py`，全部通过返回 0。"""

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from edd.diagnose import diagnose
from edd.lexicon import scan_terms

PASS = 0
FAIL = 0


def check(name: str, cond: bool, extra: str = ""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok  {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name} {extra}")


def titles(issues):
    return [i["title"] for i in issues]


print("1. 极限词必须被报出来")
hits = scan_terms("这是最好的产品，全国销量第一")
check("命中「最好」", any(h["word"] == "最好" for h in hits))
check("命中「销量第一」", any(h["word"] == "销量第一" for h in hits))
check("都标为 high", all(h["level"] == "high" for h in hits if h["word"] in ("最好", "销量第一")))

print("2. 标题过短")
r = diagnose("加湿器", ["静音"], "好用", "家电")
check("报标题过短", "标题过短" in titles(r["issues"]))

print("3. 标题正常不误报")
r = diagnose("65W 氮化镓充电器 双口快充 兼容手机笔记本 便携旅行",
             ["65W 大功率", "双口输出", "体积小 40%"],
             "重量 98g，到手价 129 元，7 天退货，一年质保，旗舰店正品。适合通勤、出差。立即加入购物车领券。",
             "数码")
check("无 high 问题", all(i["level"] != "high" for i in r["issues"]), str(titles(r["issues"])))

print("4. 缺价格锚点与信任要素")
r = diagnose("纯棉 T 恤 短袖 男女同款 夏季薄款", ["纯棉面料", "透气不闷", "多色可选"], "面料 180g，S-XL 四个尺码。", "服饰")
t = titles(r["issues"])
check("报缺价格锚点", "缺少价格锚点" in t, str(t))
check("报缺信任要素", "缺少信任要素" in t, str(t))

print("5. 价格表述风险")
r = diagnose("图书 全套 6 册", ["正版", "附答案", "同步教材"], "原价 198 元，限时秒杀最后一天。", "图书")
t = titles(r["issues"])
check("报「原价」", any("原价" in x for x in t), str(t))
check("报「最后一天」", any("最后一天" in x for x in t), str(t))

print("6. 干净样本不误报 high")
r = diagnose("65W 氮化镓充电器 双口快充 兼容手机笔记本 便携旅行",
             ["65W 大功率，笔记本也能充", "双口同时输出，手机电脑一起充", "体积比传统充电器小 40%"],
             "支持 PD/QC 协议，兼容主流手机与轻薄本。重量 98g。到手价 129 元（日常价 169 元），7 天无理由退货，一年质保，官方旗舰店正品。适合通勤、出差、旅行。立即加入购物车领 10 元券。",
             "数码")
check("综合分 ≥ 90", r["score"]["total"] >= 90, str(r["score"]))
check("无 high 问题", all(i["level"] != "high" for i in r["issues"]))

print("7. 评分随问题数下降")
r1 = diagnose("最好的保湿面霜 补水 保湿 敏感肌", ["纯天然", "100%有效"], "永久保湿，全国第一。", "美妆")
r2 = diagnose("保湿面霜 补水 敏感肌适用", ["含神经酰胺", "质地清爽", "50g 装"],
              "到手价 89 元，7 天无理由退货，旗舰店正品。适合干皮日常使用。", "美妆")
check("问题多的分更低", r1["score"]["total"] < r2["score"]["total"], f"{r1['score']['total']} vs {r2['score']['total']}")

print("8. 建议项与问题项分层")
r = diagnose("静音加湿器 家用 卧室 大容量 4L", ["静音设计", "大容量", "易清洗"],
             "噪音低于 30 分贝，容量 4L。", "家电")
check("存在 suggestions 字段", "suggestions" in r)
check("suggestions 全是 low", all(i["level"] == "low" for i in r["suggestions"]))
check("issues 无 low", all(i["level"] in ("high", "mid") for i in r["issues"]))

print(f"\n通过 {PASS}，失败 {FAIL}")
sys.exit(0 if FAIL == 0 else 1)
