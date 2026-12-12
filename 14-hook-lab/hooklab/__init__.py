# -*- coding: utf-8 -*-
"""HookLab 核心引擎包（黄金 3 秒实验室）。

    from hooklab import analyzer, remixer, storyboard, rules

四个模块都是纯函数、无 IO、无第三方依赖：
  · rules      唯一规则源（6 负向 / 6 正向 / 4 平台基准 / 改装结构 / 分镜模板）
  · analyzer   拆句拆窗 + 逐秒留存推演 + 断崖定位 + 综合评分
  · remixer    4 种结构化开篇改装 + 双曲线 Lift + 有效 VV / 分账收益
  · storyboard 4–6 镜分镜表 + 可灵 / 即梦 / Sora 中英双语 Prompt

`web/hook_engine.js` 是这三份实现的同构移植（不含 IO、不含正则），
`tools/parity_check.js` 用 `web/engine_parity.js` 里的黄金轨迹逐字段比对，
任何偏差都会让 tests.py 整套失败。
"""

__all__ = ["rules", "analyzer", "remixer", "storyboard"]
__version__ = "1.0.0"
