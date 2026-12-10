"""极简 OpenAI 兼容客户端：仅在用户显式启用时存在调用路径。"""
from __future__ import annotations

import json
import logging
import os
from typing import Dict, List, Optional, Sequence

import requests

from . import policy

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "你是企业官网判别助手。只能从用户给出的候选列表中选择一个最可能是该公司"
    "官方招聘页面的网址，或回答无法确定。禁止编造列表之外的网址。"
    "只输出 JSON：{\"choice\": <候选序号，从1开始；无法确定时为0>}。"
)


class LlmClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: Optional[str] = None,
        timeout: float = 20.0,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.model = model
        self.api_key = api_key or os.environ.get("IT_LLM_API_KEY", "")
        self.timeout = timeout

    @property
    def ready(self) -> bool:
        return bool(self.base_url and self.model and self.api_key)

    def disambiguate(self, company: str, candidates: Sequence[Dict[str, str]]) -> str:
        if not self.ready:
            return ""
        payload = policy.sanitize_payload(company, candidates)
        listing = "\n".join(
            "%d. %s | %s" % (index + 1, item["title"], item["url"])
            for index, item in enumerate(payload["candidates"])
        )
        user_prompt = "企业名称：%s\n候选列表：\n%s\n请给出选择。" % (payload["company"], listing)
        allowed = [item["url"] for item in payload["candidates"]]

        try:
            response = requests.post(
                self.base_url + "/chat/completions",
                headers={
                    "Authorization": "Bearer %s" % self.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0,
                    "max_tokens": 64,
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"].strip()
        except Exception as exc:  # noqa: BLE001
            log.info("大模型调用失败: %s", exc)
            return ""

        choice = 0
        try:
            start = content.find("{")
            end = content.rfind("}")
            parsed = json.loads(content[start:end + 1]) if start >= 0 else {}
            choice = int(parsed.get("choice", 0))
        except Exception:  # noqa: BLE001
            numbers: List[str] = []
            for char in content:
                if char.isdigit():
                    numbers.append(char)
                    break
            choice = int(numbers[0]) if numbers else 0

        if 1 <= choice <= len(allowed):
            return policy.validate_choice(allowed[choice - 1], allowed)
        return ""
