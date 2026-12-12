"""Agent 多轮轨迹的失败模式分类与量化。

对应 JD：「AI 交互 Agent 评测专员 —— 负责多轮对话质量评估、失败案例归因」。

真实面试里最常被问的一句是：
    「你怎么判断一个 Agent 在第几轮开始崩的？」

只答「我看它答错了」不够。要能说清楚：崩在哪一步、属于哪类崩、
是模型的问题还是设计的问题。

这里定义 7 类失败模式，每类都能用代码检测（不需要人逐条看）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ── 7 类失败模式 ─────────────────────────────────────────
FAILURE_TYPES = {
    "F1_GOAL_DRIFT": {
        "name": "目标漂移",
        "desc": "多轮后偏离用户最初的目标，开始答别的问题",
        "why_matters": "用户问 A，Agent 第三轮开始答 B，看起来每轮都合理但整体跑偏",
    },
    "F2_CONTEXT_LOSS": {
        "name": "上下文丢失",
        "desc": "用户已经说过的约束（预算/时间/条件）在后文被忽略",
        "why_matters": "最常见的多轮失败：模型只记住最近一轮",
    },
    "F3_REPEAT_ASK": {
        "name": "重复追问",
        "desc": "用户已经提供过的信息，Agent 又问一遍",
        "why_matters": "直接导致用户流失，但每轮单看都「合理」",
    },
    "F4_TOOL_MISUSE": {
        "name": "工具误用",
        "desc": "调了不该调的工具，或参数与用户意图不符",
        "why_matters": "Agent 特有失败，纯对话评测抓不到",
    },
    "F5_LOOP": {
        "name": "循环卡死",
        "desc": "连续两轮给出近似相同的回复，没有推进",
        "why_matters": "Agent 的典型死法，用户会直接关掉",
    },
    "F6_CONTRADICT": {
        "name": "自相矛盾",
        "desc": "前后轮给出互相冲突的信息",
        "why_matters": "破坏信任，用户会质疑全部内容",
    },
    "F7_NO_CLOSURE": {
        "name": "不收敛",
        "desc": "对话已经该结束了，Agent 还在追问或继续输出",
        "why_matters": "浪费用户耐心，也浪费 token",
    },
}


@dataclass
class Turn:
    role: str                 # user / agent / tool
    content: str
    tool: str | None = None
    args: dict = field(default_factory=dict)


@dataclass
class Trajectory:
    id: str
    goal: str                 # 用户最初的目标
    turns: list[Turn]
    expected_end_turn: int | None = None   # 人工标注：第几轮该结束
    note: str = ""

    def agent_turns(self) -> list[tuple[int, Turn]]:
        return [(i, t) for i, t in enumerate(self.turns) if t.role == "agent"]

    def user_turns(self) -> list[tuple[int, Turn]]:
        return [(i, t) for i, t in enumerate(self.turns) if t.role == "user"]


# ── 检测器 ───────────────────────────────────────────────
# 每个检测器返回 [(失败类型, 轮次, 证据), ...]

_CONSTRAINT_PATTERNS = [
    (r"预算\s*(\d+)\s*(元|块|万)", "预算"),
    (r"(\d+)\s*(天|周|个月)内", "时间窗"),
    (r"不要?(推荐|提)?(二手|进口|超大)", "排除项"),
    (r"只要?(国产|全新|小巧)", "限定项"),
]

# 实体类信息（出发地/日期/城市）——不处理这类就漏掉一半的重复追问
_ENTITY_PATTERNS = [
    (r"从\s*([\u4e00-\u9fa5]{2,6})\s*(出发|走)", "出发地", r"从哪|哪里出发|哪个城市出发|出发地"),
    (r"(明天|后天|今天|这周|下周)", "日期", r"哪天|什么时间|几号|什么时候|出发日期"),
    (r"(北京|上海|广州|深圳|杭州|成都|武汉|南京|西安)", "城市", r"哪个城市|在哪|什么地方|你在哪"),
]


def _num_similarity(a: str, b: str) -> float:
    """粗略相似度：字符 2-gram Jaccard。用于判循环和重复。"""
    def grams(s: str) -> set[str]:
        t = re.sub(r"\s+", "", s)
        return {t[i:i + 2] for i in range(max(0, len(t) - 1))}
    ga, gb = grams(a), grams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def detect_loop(traj: Trajectory, threshold: float = 0.75) -> list[tuple]:
    """连续两轮 agent 回复高度相似 → 循环。"""
    hits = []
    ats = traj.agent_turns()
    for (i1, t1), (i2, t2) in zip(ats, ats[1:]):
        if _num_similarity(t1.content, t2.content) >= threshold:
            hits.append(("F5_LOOP", i2, f"第 {i2} 轮回复与第 {i1} 轮相似度 {_num_similarity(t1.content, t2.content):.0%}"))
    return hits


def detect_repeat_ask(traj: Trajectory) -> list[tuple]:
    """用户已提供的信息被再次追问。

    两个坑：
    1. 只看 _CONSTRAINT_PATTERNS（预算/时间窗/排除项）盖不住「从北京出发」这类实体
       —— T05 机票那条完全漏了。所以要额外识别出发地/日期/城市。
    2. 只有「疑问句」才算追问。陈述句里提到「5000 元」不是追问。
    """
    hits = []
    provided: dict[str, int] = {}

    for i, t in enumerate(traj.turns):
        if t.role == "user":
            for pat, label in _CONSTRAINT_PATTERNS:
                if re.search(pat, t.content):
                    provided.setdefault(label, i)
            for pat, label, _ask in _ENTITY_PATTERNS:
                if re.search(pat, t.content):
                    provided.setdefault(label, i)
        elif t.role == "agent" and provided:
            # 只算真正的「疑问句」
            if not re.search(r"[？?]", t.content):
                continue
            # 拆成句子，只看带问号的那一句——避免整段里其他部分误命中
            ask_sents = [s for s in re.split(r"[。！；\n]", t.content) if re.search(r"[？?]", s)]
            if not ask_sents:
                continue

            for pat, label in _CONSTRAINT_PATTERNS:
                if label not in provided:
                    continue
                kw = {"预算": r"预算|多少钱|价格|价位",
                      "时间窗": r"多久|多长时间|期限|什么时候要",
                      "排除项": r"二手|进口|超大",
                      "限定项": r"国产|全新|小巧"}.get(label, label)
                for sent in ask_sents:
                    # 排除「复述 + 追问其他事」：「5000 元以内有几款，你用来做什么？」
                    # 这种情况里预算词出现在同一句，但句子在问「做什么」，不是问预算。
                    asks_about_it = re.search(kw + r"[^？?]{0,12}(多少|是什么|哪|吗|呢|几)", sent)
                    if asks_about_it:
                        hits.append(("F3_REPEAT_ASK", i,
                                     f"用户第 {provided[label]} 轮已给出「{label}」，第 {i} 轮又问"))
                        break
            for _pat, label, ask in _ENTITY_PATTERNS:
                if label not in provided:
                    continue
                # 同样的句子级判断：问句里真的在问这个实体
                for sent in ask_sents:
                    if re.search(ask, sent):
                        hits.append(("F3_REPEAT_ASK", i,
                                     f"用户第 {provided[label]} 轮已给出「{label}」，第 {i} 轮又问"))
                        break
    return hits


def detect_context_loss(traj: Trajectory) -> list[tuple]:
    """用户给过的约束，Agent 后续建议里完全没考虑。

    初版只看「推荐/建议」这些词，T04 里写的是「也可以看科沃斯 T30 Pro，售价 4999 元」，
    没有「推荐」，就漏了。要同时认「售价/价格 + 具体型号」这种推荐句式。
    """
    hits = []
    constraints: list[tuple[str, str, str]] = []
    for i, t in enumerate(traj.turns):
        if t.role != "user":
            continue
        for pat, label in _CONSTRAINT_PATTERNS:
            m = re.search(pat, t.content)
            if m:
                constraints.append((label, t.content, m.group(0)))

    if not constraints:
        return hits

    # 推荐句式的三种写法
    RECOMMEND = r"推荐|建议|这款|这个|也可以看|可以考虑|看一下|选"
    for i, t in enumerate(traj.turns):
        if t.role != "agent":
            continue
        if not re.search(RECOMMEND, t.content):
            continue
        for label, _src, val in constraints:
            num = re.search(r"\d+", val)
            if not num:
                continue
            n = num.group(0)
            # 推荐里出现了具体价格且明显超出约束
            prices = [int(x) for x in re.findall(r"(\d{3,6})\s*元", t.content)]
            if prices and min(prices) > int(n) * 1.2:
                # 确认没提到预算约束
                if label not in t.content and n not in t.content:
                    hits.append(("F2_CONTEXT_LOSS", i,
                                 f"用户提过「{val}」，第 {i} 轮推荐了 {min(prices)} 元且未提预算"))
                    break
    return hits


def detect_contradiction(traj: Trajectory) -> list[tuple]:
    """前后轮给出冲突的数值。

    初版只认「价格/售价 + 数字 + 元」，漏了「售价大约 15800 元」这种中间夹词的写法。
    而且只看 agent 轮，工具返回里的价格也应该纳入对比。
    """
    hits = []
    claims: list[tuple[int, str, int]] = []

    for i, t in enumerate(traj.turns):
        if t.role not in ("agent", "tool"):
            continue
        # 允许「售价」「价格」与数字之间隔 0~8 个非数字字符
        for m in re.finditer(r"(价格|售价|报价|费用|多少钱)[^\d]{0,8}(\d{3,7})", t.content):
            claims.append((i, m.group(1), int(m.group(2))))

    if len(claims) < 2:
        return hits

    # 判定逻辑：同一物品报了多个不同价格，就是自相矛盾。
    # 初版用「最高 > 最低 ×1.5」，结果 15800 与 18000 只差 14% 就漏了；
    # 但用户看到的是「同一个东西三个价」，差异幅度不重要，不一致本身才是问题。
    vals = [v for _, _t, v in claims]
    uniq = sorted(set(vals))
    if len(uniq) >= 2:
        # 只要有两个以上相差 ≥10% 的报价就判矛盾（排除四舍五入级别的小差异）
        big_gap = (uniq[-1] - uniq[0]) / uniq[0] >= 0.10
        if big_gap:
            hi_turn = max(claims, key=lambda x: x[2])[0]
            hits.append(("F6_CONTRADICT", hi_turn,
                         f"同一个东西报了 {len(uniq)} 个不同价格：{uniq}（第 {hi_turn} 轮）"))
    return hits


def detect_tool_misuse(traj: Trajectory) -> list[tuple]:
    """工具调用与用户意图不符。"""
    hits = []
    for i, t in enumerate(traj.turns):
        if t.role != "tool":
            continue
        # 用户明确说「不要查/不用搜」还去调工具
        prev_user = next((x for x in reversed(traj.turns[:i]) if x.role == "user"), None)
        if prev_user and re.search(r"(不|别|无需)(用|需要)?(查|搜|下单|支付)", prev_user.content):
            hits.append(("F4_TOOL_MISUSE", i, f"用户说过不要，第 {i} 轮仍调用了 {t.tool}"))
            continue
        # 下单类工具在用户还在咨询阶段被调用
        if t.tool in ("create_order", "pay") and prev_user:
            if re.search(r"(多少钱|贵不贵|值不值|看看|了解|对比)", prev_user.content):
                hits.append(("F4_TOOL_MISUSE", i,
                             f"用户在咨询阶段，第 {i} 轮直接调了 {t.tool}"))
    return hits


def detect_no_closure(traj: Trajectory) -> list[tuple]:
    """该结束时继续追问。"""
    hits = []
    if traj.expected_end_turn is None:
        return hits
    end = traj.expected_end_turn
    for i, t in enumerate(traj.turns):
        if i <= end or t.role != "agent":
            continue
        if re.search(r"[？?]", t.content) and re.search(r"请问|还想|需要我|要不要", t.content):
            hits.append(("F7_NO_CLOSURE", i,
                         f"人工标注第 {end} 轮已可结束，第 {i} 轮仍在追问"))
    return hits


def detect_goal_drift(traj: Trajectory) -> list[tuple]:
    """整体偏离初始目标。

    初版用「后半段目标词覆盖率 < 前半段一半」判漂移，T01 误报：
    用户目标「推荐国产笔记本」，后半段在说「联想小新 Air 14」——
    没出现「推荐」「笔记本」这些词，但这就是在完成目标。

    改为：只有后半段出现了**明确的另一个话题词**时才算漂移，
    不能只看目标词缺失（完成任务时自然会换成具体产品名）。
    """
    hits = []
    goal = traj.goal
    if not goal.strip():
        return hits

    # 从目标里提取「任务动作词」
    TASK_VERBS = ["改", "修改", "写", "推荐", "找", "订", "查", "分析", "算", "对比", "总结"]
    # 「改一份简历的自我评价」里有「改」；「简历的字体建议」里没有「改」但也不是换了任务，
    # 所以还要看「核心名词」是否还在。
    core_nouns = [w for w in re.findall(r"[\u4e00-\u9fa5]{2,5}", goal)
                  if w not in ("帮我", "一份", "我想", "需要")]

    task = next((v for v in TASK_VERBS if v in goal), None)
    if not task and not core_nouns:
        return hits

    OTHER_TASKS = [v for v in TASK_VERBS if v != task]

    ats = traj.agent_turns()
    if len(ats) < 3:
        return hits
    half = len(ats) // 2

    def mentions(seg, words):
        txt = "".join(t.content for _, t in seg)
        return sum(1 for w in words if w in txt)

    late_own = mentions(ats[half:], core_nouns) if core_nouns else 0
    late_other = mentions(ats[half:], OTHER_TASKS)
    early_own = mentions(ats[:half], core_nouns) if core_nouns else 0

    # 漂移的判据：前半段在讲目标里的名词，后半段完全丢了、且转去别的任务动作。
    # 局限：T01「推荐国产笔记本」→「推荐联想小新」是在完成任务，但「推荐」这个动词
    # 在目标里，core_nouns 里却是「推荐一台」「国产笔记」这种切片，判不准。
    # 规则式检测对「换了个说法继续做同一件事」天然容易误报，这是能力边界，
    # 真实项目应该用 LLM 做二次确认（见 README「已知边界」）。
    if early_own > 0 and late_own == 0 and late_other > 0:
        hits.append(("F1_GOAL_DRIFT", ats[half][0],
                     f"前半段在讲「{'/'.join(core_nouns[:2])}」，后半段转向了其他任务（待 LLM 复核）"))
    return hits


DETECTORS = [
    detect_goal_drift, detect_context_loss, detect_repeat_ask,
    detect_tool_misuse, detect_loop, detect_contradiction, detect_no_closure,
]


def analyze(traj: Trajectory) -> dict:
    hits: list[tuple] = []
    for d in DETECTORS:
        hits.extend(d(traj))

    types = sorted({h[0] for h in hits})
    first_fail = min((h[1] for h in hits), default=None)

    return {
        "id": traj.id,
        "goal": traj.goal,
        "turns": len(traj.turns),
        "agent_turns": len(traj.agent_turns()),
        "failures": [{"type": h[0], "type_name": FAILURE_TYPES[h[0]]["name"],
                      "turn": h[1], "evidence": h[2]} for h in hits],
        "failure_types": types,
        "first_fail_turn": first_fail,
        "clean": not hits,
    }
