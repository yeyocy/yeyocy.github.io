"""平台规则：不同平台的硬约束不一样，选题阶段就要按平台生成，而不是写完再改。

这些规则来自各平台公开的创作者规范与实操经验，标注了来源类型：
- 硬规则（超了直接不通过/被限流）
- 软规则（影响推荐量）
"""

from dataclasses import dataclass


@dataclass
class Platform:
    key: str
    name: str
    title_max: int
    title_best: tuple[int, int]
    body_min: int
    body_max: int
    tags: tuple[int, int]
    hook_seconds: int
    notes: list[str]


PLATFORMS: dict[str, Platform] = {
    "xhs": Platform(
        key="xhs", name="小红书",
        title_max=20, title_best=(12, 18),
        body_min=300, body_max=800, tags=(5, 10), hook_seconds=3,
        notes=[
            "标题 20 字是硬上限，超过会被截断（软规则：12-18 字点击率最高）",
            "正文前 2 行是唯一露出部分，钩子必须在前 20 字内",
            "标签 5-10 个，1 个大词 + 3 个精准词 + 2 个长尾词",
            "正文里出现「最」「第一」等绝对化用语会被限流",
        ],
    ),
    "douyin": Platform(
        key="douyin", name="抖音",
        title_max=30, title_best=(15, 25),
        body_min=200, body_max=400, tags=(3, 5), hook_seconds=3,
        notes=[
            "前 3 秒决定完播，必须给冲突/结果/疑问，不能铺垫",
            "脚本 60-90 秒约 200-300 字，按每秒 3-4 字算",
            "标题不超过 30 字，正文靠口播，不靠文字",
            "带货内容需在开头或结尾明示广告属性",
        ],
    ),
    "gzh": Platform(
        key="gzh", name="公众号",
        title_max=64, title_best=(16, 28),
        body_min=1200, body_max=3000, tags=(0, 0), hook_seconds=0,
        notes=[
            "标题 64 字是技术上限，但列表页只显示约 20 字",
            "正文需要小标题分段，单段不超过 5 行",
            "没有标签机制，靠「在看/转发」传播，结尾要有转发理由",
            "长文适合做方法论沉淀，不适合做即时种草",
        ],
    ),
    "shipin": Platform(
        key="shipin", name="视频号",
        title_max=30, title_best=(15, 25),
        body_min=200, body_max=400, tags=(2, 4), hook_seconds=3,
        notes=[
            "用户年龄结构偏大，少用网络黑话",
            "前 3 秒同样关键，但更吃「有用」而不是「有趣」",
            "社交推荐权重高，结尾引导转发效果明显",
        ],
    ),
}


def get(key: str) -> Platform | None:
    return PLATFORMS.get(key)


def all_keys() -> list[str]:
    return list(PLATFORMS.keys())
