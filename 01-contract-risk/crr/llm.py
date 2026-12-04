"""LLM 适配层：把「用哪个模型」和「怎么用模型」解耦。

设计要点（面试常问）：
    - 为什么要有 Mock？ 因为项目必须能在没有任何 API key 的机器上跑起来、能被 CI 测试。
      依赖外部服务才能跑的项目，别人 clone 下来就废了。
    - 为什么用 urllib 而不是 openai SDK？ 减少依赖。DeepSeek / 通义 / Moonshot / 本地
      vLLM 都兼容 OpenAI 的 /chat/completions 协议，换 base_url 就能换模型。
    - 为什么要 available()？ 上层据此决定降级到纯规则模式，而不是抛异常。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class BaseLLM:
    name = "base"
    model = ""

    def available(self) -> bool:
        return False

    def complete(self, system: str, user: str, temperature: float = 0.2,
                 max_tokens: int = 1200) -> str:
        raise NotImplementedError


class MockLLM(BaseLLM):
    """离线桩：不产生任何网络请求，上层会走模板渲染。"""

    name = "mock"
    model = "none"

    def available(self) -> bool:
        return True

    def complete(self, system: str, user: str, temperature: float = 0.2,
                 max_tokens: int = 1200) -> str:
        return ""


class OpenAICompatLLM(BaseLLM):
    """任何兼容 OpenAI /chat/completions 协议的服务。"""

    def __init__(self, name: str, base_url: str, model: str, api_key_env: str,
                 api_key: str | None = None):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or os.environ.get(api_key_env, "")

    def available(self) -> bool:
        return bool(self.api_key)

    def complete(self, system: str, user: str, temperature: float = 0.2,
                 max_tokens: int = 1200) -> str:
        if not self.available():
            raise RuntimeError(f"{self.name} 未配置 API key")
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:300]
            raise RuntimeError(f"{self.name} HTTP {e.code}: {body}") from e
        return data["choices"][0]["message"]["content"]


PROVIDERS = {
    # 国内几家都兼容 OpenAI 协议，改 base_url + model 即可
    "deepseek": lambda: OpenAICompatLLM(
        "deepseek", "https://api.deepseek.com", "deepseek-chat", "DEEPSEEK_API_KEY"
    ),
    "qwen": lambda: OpenAICompatLLM(
        "qwen",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "qwen-plus",
        "DASHSCOPE_API_KEY",
    ),
    "moonshot": lambda: OpenAICompatLLM(
        "moonshot", "https://api.moonshot.cn/v1", "moonshot-v1-8k", "MOONSHOT_API_KEY"
    ),
    "siliconflow": lambda: OpenAICompatLLM(
        "siliconflow",
        "https://api.siliconflow.cn/v1",
        "Qwen/Qwen2.5-7B-Instruct",
        "SILICONFLOW_API_KEY",
    ),
}


def get_llm(provider: str = "auto") -> BaseLLM:
    """auto：按顺序找第一个可用的；都不行就返回 Mock。"""
    if provider != "auto":
        factory = PROVIDERS.get(provider)
        if not factory:
            raise ValueError(f"未知 provider: {provider}，可选 {list(PROVIDERS)}")
        return factory()

    for factory in PROVIDERS.values():
        llm = factory()
        if llm.available():
            return llm
    return MockLLM()
