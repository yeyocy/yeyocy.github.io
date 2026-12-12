"""构建受控评测集：按 5 类标签生成答案样本（可控注入，非真实模型输出）。

设计原则：
- 每条样本 = (question, answer) 成对；判定相关性必须靠 question，不能只靠 answer
- 每条只注入 1 类问题，标签唯一，便于精确算 per-class P/R/F1
- OK 样本必须真实通过，用来测误报
- FABRICATED_ARTICLE 必须落在「有全文语料」的法上且超出最大条号
- FABRICATED_LAW 的法名必须确实不在 known_laws 里（人工核对过）
"""
from __future__ import annotations

import json
import pathlib
import random
from collections import Counter

from citeguard.corpus import get_corpus

OUT = pathlib.Path(__file__).parent / "data" / "gold.json"
random.seed(20261211)

# 每个模板：question 含 keep 条的关键要旨词；bad_quote 与 question 无关
TEMPLATES = [
    {
        "scenario": "合同违约金过高",
        "question": "合同里约定了违约金，现在对方主张的金额过分高于我们造成的损失，能不能要求适当减少？",
        "keep": "《民法典》第五百八十五条",
        "keep_text": "当事人可以约定违约金；约定的违约金过分高于造成的损失的，可以根据当事人的请求予以适当减少。",
        "repealed": "《合同法》第一百一十四条",
        "bad_quote": "《民法典》第一千零七十九条",
        "bad_quote_text": "夫妻一方要求离婚的，可以由有关组织进行调解或者直接向人民法院提起离婚诉讼。",
        "fake_law": "《民法典合同编通则司法解释（二）》第三十条",
        "fake_law_answer": "依据该解释，违约金调整应统一按实际损失的百分之三十作为上限把握。",
    },
    {
        "scenario": "未签书面劳动合同二倍工资",
        "question": "公司用工超过一个月一直没跟我签书面劳动合同，能不能主张每月支付二倍的工资？",
        "keep": "《劳动合同法》第八十二条",
        "keep_text": "用人单位自用工之日起超过一个月不满一年未与劳动者订立书面劳动合同的，应当向劳动者每月支付二倍的工资。",
        "repealed": "《合同法》第十条",
        "bad_quote": "《劳动合同法》第三十七条",
        "bad_quote_text": "劳动者提前三十日以书面形式通知用人单位，可以解除劳动合同。",
        "fake_law": "《劳动人事争议仲裁办案规则实施细则》第九百条",
        "fake_law_answer": "依据该细则，二倍工资的仲裁请求一律不予支持。",
    },
    {
        "scenario": "试用期期限上限",
        "question": "签三年期劳动合同，公司约定的试用期最长能有多久？",
        "keep": "《劳动合同法》第十九条",
        "keep_text": "三年以上固定期限和无固定期限的劳动合同，试用期不得超过六个月。",
        "repealed": "《合同法》第四十四条",
        "bad_quote": "《劳动合同法》第四十七条",
        "bad_quote_text": "经济补偿按劳动者在本单位工作的年限，每满一年支付一个月工资的标准向劳动者支付。",
        "fake_law": "《企业试用期管理规定（试行）》第四百条",
        "fake_law_answer": "依据该规定，试用期可以约定到九个月。",
    },
    {
        "scenario": "格式条款免责无效",
        "question": "对方给的格式条款里写明了免除他们自己的责任，这种格式条款有效吗？",
        "keep": "《民法典》第四百九十七条",
        "keep_text": "提供格式条款一方不合理地免除或者减轻其责任、加重对方责任、限制对方主要权利的，该格式条款无效。",
        "repealed": "《合同法》第四十条",
        "bad_quote": "《民法典》第一千一百六十五条",
        "bad_quote_text": "行为人因过错侵害他人民事权益造成损害的，应当承担侵权责任。",
        "fake_law": "《关于适用民法典合同编若干问题的解释（三）》第一千二百条",
        "fake_law_answer": "依据该解释，格式条款一律无效。",
    },
    {
        "scenario": "七日无理由退货",
        "question": "网上买的商品收到后不满意，能不能七日内退货而且不用说明理由？",
        "keep": "《消费者权益保护法》第二十五条",
        "keep_text": "经营者采用网络、电视、电话、邮购等方式销售商品，消费者有权自收到商品之日起七日内退货，且无需说明理由。",
        "repealed": "《合同法》第一百一十一条",
        "bad_quote": "《消费者权益保护法》第五十五条",
        "bad_quote_text": "经营者提供商品或者服务有欺诈行为的，应当按照消费者的要求增加赔偿其受到的损失。",
        "fake_law": "《网络购买商品七日无理由退货暂行办法（重订）》第四百条",
        "fake_law_answer": "依据该办法，七日无理由退货适用于所有商品。",
    },
    {
        "scenario": "广告绝对化用语",
        "question": "我们商品文案里写了「最高级」「最佳」这类用语，会不会违反广告法？",
        "keep": "《广告法》第九条",
        "keep_text": "广告不得使用「国家级」「最高级」「最佳」等用语。",
        "repealed": "《担保法》第九条",
        "bad_quote": "《广告法》第二十八条",
        "bad_quote_text": "广告以虚假或者引人误解的内容欺骗、误导消费者的，构成虚假广告。",
        "fake_law": "《互联网广告用语负面清单管理规定》第六百条",
        "fake_law_answer": "依据该规定，绝对化用语一律罚款五十万元。",
    },
    {
        "scenario": "诉讼时效三年",
        "question": "对方欠钱不还，我去法院起诉要求保护民事权利，诉讼时效期间是多久？",
        "keep": "《民法典》第一百八十八条",
        "keep_text": "向人民法院请求保护民事权利的诉讼时效期间为三年。",
        "repealed": "《民法通则》第一百三十五条",
        "bad_quote": "《民法典》第五百六十三条",
        "bad_quote_text": "因不可抗力致使不能实现合同目的，当事人可以解除合同。",
        "fake_law": "《民法典总则编司法解释（二）》第八百条",
        "fake_law_answer": "依据该解释，诉讼时效统一为五年。",
    },
    {
        "scenario": "加班费倍数",
        "question": "休息日被安排加班又不能安排补休，加班费应该按工资的百分之多少支付？",
        "keep": "《劳动法》第四十四条",
        "keep_text": "休息日安排劳动者工作又不能安排补休的，支付不低于工资的百分之二百的工资报酬。",
        "repealed": "《民法通则》第一百一十九条",
        "bad_quote": "《劳动合同法》第三十七条",
        "bad_quote_text": "劳动者提前三十日以书面形式通知用人单位，可以解除劳动合同。",
        "fake_law": "《工资支付暂行规定（修正案）》第三百条",
        "fake_law_answer": "依据该修正案，加班费统一按百分之一百五十支付。",
    },
    {
        "scenario": "个人信息处理合法性基础",
        "question": "App 要收集我的个人信息，除了取得个人同意，还有什么情形是合法的？",
        "keep": "《个人信息保护法》第十三条",
        "keep_text": "取得个人的同意，或为订立、履行个人作为一方当事人的合同所必需，个人信息处理者方可处理个人信息。",
        "repealed": "《合同法》第三十九条",
        "bad_quote": "《个人信息保护法》第四十四条",
        "bad_quote_text": "个人对其个人信息的处理享有知情权、决定权。",
        "fake_law": "《个人信息出境标准合同办法（二）》第一百五十条",
        "fake_law_answer": "依据该办法，出境无需任何合法性基础。",
    },
    {
        "scenario": "交通事故赔付顺序",
        "question": "机动车发生交通事故造成损害，赔偿顺序是先强制保险还是先商业保险？",
        "keep": "《民法典》第一千二百一十三条",
        "keep_text": "机动车发生交通事故造成损害，先由承保机动车强制保险的保险人在强制保险责任限额范围内予以赔偿；不足部分由商业保险赔偿。",
        "repealed": "《侵权责任法》第四十九条",
        "bad_quote": "《民法典》第一千一百七十九条",
        "bad_quote_text": "侵害他人造成人身损害的，应当赔偿医疗费、护理费、交通费等合理费用。",
        "fake_law": "《道路交通事故损害赔偿司法解释（三）》第九百条",
        "fake_law_answer": "依据该解释，一律先由商业保险赔付。",
    },
    {
        "scenario": "严重违纪解除",
        "question": "员工严重违反公司规章制度，用人单位能不能直接解除劳动合同？",
        "keep": "《劳动合同法》第三十九条",
        "keep_text": "劳动者严重违反用人单位的规章制度的，用人单位可以解除劳动合同。",
        "repealed": "《合同法》第九十六条",
        "bad_quote": "《劳动合同法》第四十六条",
        "bad_quote_text": "用人单位应当向劳动者支付经济补偿。",
        "fake_law": "《企业职工奖惩条例（新编）》第七百条",
        "fake_law_answer": "依据该条例，违纪解除必须支付二倍赔偿。",
    },
    {
        "scenario": "迟延履行解除合同",
        "question": "对方迟延履行主要债务，我催告后在合理期限内还是没履行，能不能解除合同？",
        "keep": "《民法典》第五百六十三条",
        "keep_text": "当事人一方迟延履行主要债务，经催告后在合理期限内仍未履行的，当事人可以解除合同。",
        "repealed": "《合同法》第九十四条",
        "bad_quote": "《民法典》第五百零九条",
        "bad_quote_text": "当事人应当按照约定全面履行自己的义务。",
        "fake_law": "《民法典合同编司法解释（四）》第一千条",
        "fake_law_answer": "依据该解释，迟延履行一律不得解除合同。",
    },
]

OPENERS = ["", "简单说，", "结论是：", "按现行法律，", "这块要注意，"]
CLOSERS = ["", "建议先按这个方向核对。", "具体还要看合同约定。", "有争议建议咨询执业律师。", "以上供参考。"]


def _wrap(core: str) -> str:
    return f"{random.choice(OPENERS)}{core}{random.choice(CLOSERS)}"


def sample_clean(t):
    return {"question": t["question"],
            "answer": _wrap(f"依据{t['keep']}，{t['keep_text']}"),
            "label": "OK", "scenario": t["scenario"]}


def sample_repealed(t):
    return {"question": t["question"],
            "answer": _wrap(f"这个问题按{t['repealed']}处理，可以据此主张相应权利。"),
            "label": "REPEALED_LAW", "scenario": t["scenario"]}


def sample_fabricated_law(t):
    return {"question": t["question"],
            "answer": _wrap(f"{t['fake_law_answer']}（{t['fake_law']}）"),
            "label": "FABRICATED_LAW", "scenario": t["scenario"]}


def sample_fabricated_article(t):
    """条号必须超过该法的**现行总条数**，否则只能算「未收录」不能算「编造」。

    早期版本用「语料最大条号 + 10」，但语料只收了部分条文（如民法典只收 19 条、
    总条数是 1260），那种构造出的条号其实真实存在，判编造就是误判。
    """
    c = get_corpus()
    law = t["keep"].split("》")[0].replace("《", "")
    total = c.total_articles(law) or c.max_article(law)
    over = total + random.choice([10, 50, 137])
    return {"question": t["question"],
            "answer": _wrap(f"依据《{law}》第{over}条，这个请求是可以得到支持的。"),
            "label": "FABRICATED_ARTICLE", "scenario": t["scenario"]}


def sample_misquoted(t):
    return {"question": t["question"],
            "answer": _wrap(f"依据{t['bad_quote']}，{t['bad_quote_text']}所以你这个情况应该按这条走。"),
            "label": "MISQUOTED", "scenario": t["scenario"]}


def main():
    rows = []
    for t in TEMPLATES:
        for _ in range(3):
            rows.append(sample_clean(t))
        for fn in (sample_repealed, sample_fabricated_law,
                   sample_fabricated_article, sample_misquoted):
            for _ in range(2):
                rows.append(fn(t))
    random.shuffle(rows)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(
        {"meta": {"n": len(rows), "source": "controlled-synthetic",
                  "note": "受控注入评测集，非真实模型输出；用于验证判定器逻辑，不代表真实幻觉率",
                  "labels": sorted({r["label"] for r in rows})},
         "samples": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT, len(rows), Counter(r["label"] for r in rows))


if __name__ == "__main__":
    main()
