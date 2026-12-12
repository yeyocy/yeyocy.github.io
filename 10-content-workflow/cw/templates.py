"""选题模板库：把「写什么」拆成 人群 × 痛点 × 结构 的组合。

为什么用模板而不是让 LLM 自由生成：
1. 内容运营的日常不是"想不出创意"，而是"要在 30 分钟内产出 10 条能投的选题"。
   模板保证下限，人的判断负责上限。
2. 模板可复用、可评估、可迭代——LLM 生成的选题无法沉淀成组织能力。
3. 每个模板都对应一种被验证过的内容结构，不是拍脑袋的分类。
"""

from dataclasses import dataclass, field


@dataclass
class Structure:
    key: str
    name: str
    desc: str
    title_patterns: list[str]
    hooks: list[str]
    outline: list[str]
    best_for: list[str]      # 适合的内容目标
    risk: str = ""           # 用这个结构容易出的问题


STRUCTURES: list[Structure] = [
    Structure(
        key="pain",
        name="痛点型",
        desc="先描述用户的具体困境，再给解法。最容易引发「说的就是我」的共鸣。",
        title_patterns=[
            "关于{pain}，{audience}最该知道的一件事",
            "被{pain}困住的{audience}，这条别划走",
            "{audience}的{pain}，其实有解",
        ],
        hooks=[
            "如果你也在为{pain}发愁，这条一定要看完",
            "先说结论：{pain}不是你的问题，是方法的问题",
            "我聊了身边 20 个{audience}，{pain}的占 8 成",
        ],
        outline=["具体场景还原（越细节越好）", "为什么会这样（给一个反常识的解释）",
                 "我的解法（1-3 步，可执行）", "结果（给数字或对比）"],
        best_for=["种草", "拉新", "建立专业感"],
        risk="容易写成抱怨，必须在前 3 行内转向解法",
    ),
    Structure(
        key="compare",
        name="对比型",
        desc="A vs B，给出选择理由。用户在做决策时搜索量最大。",
        title_patterns=[
            "{a}和{b}到底怎么选？我用了 3 个月说结论",
            "别急着买{a}，先看{b}",
            "{a} vs {b}：差的不只是价格",
        ],
        hooks=[
            "两个都买了，说点真话",
            "如果你在{a}和{b}之间犹豫，先看这 3 点",
            "我把{a}和{b}放在一起比了一周",
        ],
        outline=["对比维度先说清（不比参数比体验）", "各自适合谁",
                 "我最后选了哪个、为什么", "什么情况下我会改主意"],
        best_for=["决策期转化", "带货", "测评"],
        risk="容易变成参数罗列，必须给「适合谁」的结论",
    ),
    Structure(
        key="list",
        name="清单型",
        desc="N 个方法/物品/坑。收藏率最高，适合做沉淀内容。",
        title_patterns=[
            "{audience}必看的 {n} 个{thing}",
            "我踩过的 {n} 个{thing}坑，你别踩了",
            "{n} 个{thing}，第 {k} 个最有用",
        ],
        hooks=[
            "整理了一晚上，{n} 个{thing}一次说完",
            "这 {n} 个{thing}，我按有用程度排了序",
            "先说最没用的那个，省得你浪费时间",
        ],
        outline=["一句话说清这份清单解决什么问题", "逐条展开（每条 2-3 句，带具体例子）",
                 "最推荐的一条单独强调", "引导收藏/评论补充"],
        best_for=["收藏", "涨粉", "建立专业感"],
        risk="条目太多会稀释，控制在 5-7 条",
    ),
    Structure(
        key="story",
        name="故事型",
        desc="一个具体的人、一件具体的事。适合做品牌人格化。",
        title_patterns=[
            "我用{thing}做了一件小事，结果{result}",
            "{audience}的第 {n} 个月，我决定换个做法",
            "那天{scene}，我突然想明白一件事",
        ],
        hooks=[
            "这件事我憋了很久想说",
            "先说结果：{result}，过程比结果离谱",
            "如果不是那天{scene}，我不会做这个决定",
        ],
        outline=["场景切入（时间地点人物，不要概括）", "冲突/转折",
                 "做了什么", "结果 + 一句反思"],
        best_for=["品牌", "人设", "长期信任"],
        risk="容易自嗨，结尾必须回到「对读者有什么用」",
    ),
    Structure(
        key="contrarian",
        name="反常识型",
        desc="挑战一个普遍认知。流量最高，也最容易被喷。",
        title_patterns=[
            "别再用{thing}了，{reason}",
            "{thing}根本没用，除非你{condition}",
            "关于{thing}，大部分人搞反了",
        ],
        hooks=[
            "这句话可能会得罪人，但我还是要说",
            "如果你也在{thing}这件事上走过弯路，先停一下",
            "我知道很多人不同意，但数据是这样的",
        ],
        outline=["先说大家普遍怎么做", "为什么这么做有问题（给依据）",
                 "正确的做法是什么", "承认边界：什么情况下老办法是对的"],
        best_for=["破圈", "涨粉", "建立观点"],
        risk="必须有依据，且要主动承认边界，否则变成标题党",
    ),
]


def get(key: str) -> Structure | None:
    return next((s for s in STRUCTURES if s.key == key), None)


def all_keys() -> list[str]:
    return [s.key for s in STRUCTURES]
