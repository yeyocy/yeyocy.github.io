# -*- coding: utf-8 -*-
"""OfferRadar 核心引擎包。

    from radar import jd_xray, ai_smell, funnel

三个模块都是纯函数、无 IO、无第三方依赖：
  · jd_xray   JD 反画饼透视镜（18 类红灯 + 硬门槛 + 5 维雷达 + 简历选版）
  · ai_smell  去 AI 味话术诊断（0–100 分 + 人话改写）
  · funnel    投递漏斗统计与 A/B 显著性（卡方 / 差值置信区间）

`web/` 下的同名 JS 引擎是这三份实现的同构移植，`tools/parity_check.js` 会用
`web/engine_parity.js` 里的黄金轨迹逐条比对，任何偏差都会让 tests.py 挂掉。
"""

__all__ = ["jd_xray", "ai_smell", "funnel"]
__version__ = "1.0.0"
