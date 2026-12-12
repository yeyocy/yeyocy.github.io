# -*- coding: utf-8 -*-
"""PolicyWar · 灰产攻防实验室的核心包。

三层引擎 + 红队变异 + 经营损益，全部纯标准库实现。
"""

from . import detector, economics, lexicon, redteam  # noqa: F401

__all__ = ["detector", "economics", "lexicon", "redteam"]
__version__ = "1.0.0"
