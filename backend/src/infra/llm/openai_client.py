"""OpenAI API を使った LLMClient のインフラ実装。

LLMClient Protocol（domain/ports/llm/client.py）を満たす。

設定:
    環境変数 OPENAI_API_KEY に OpenAI の API キーを設定する。

使用例:
    config = OpenAIConfig()
    client = OpenAILLMClient(config)
    output = client.completion(
        system_prompt="...",
        user_prompt="...",
        response_format=TradingSignal,
        model=GPTModel.GPT_4O,
    )
"""

from __future__ import annotations

import logging
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel

from src.config.app_config import OpenAIConfig
from src.domain.enums.llm_model import LLMModel
from src.domain.ports.llm.client import LLMClient, LLMOutput

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class OpenAILLMClient:
    """OpenAI API を呼び出す LLMClient 実装。

    LLMClient Protocol を満たす。
    api_key が空の場合は初期化時に ValueError を送出する。
    """

    def __init__(self, config: OpenAIConfig) -> None:
        if not config.api_key:
            raise ValueError("OPENAI_API_KEY が設定されていません。")
        self._client = OpenAI(
            api_key=config.api_key,
            timeout=config.timeout_seconds,
        )

    def run_agent(
        self,
        system_prompt: str,
        user_prompt: str,
        model: LLMModel,
    ) -> str:
        """テキスト補完を行い、レスポンス文字列を返す。"""
        response = self._client.chat.completions.create(
            model=str(model),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content or ""
        logger.debug("run_agent model=%s chars=%d", model, len(content))
        return content

    def completion(
        self,
        system_prompt: str,
        user_prompt: str,
        response_format: type[T],
        model: LLMModel,
    ) -> LLMOutput[T]:
        """構造化出力（Structured Outputs）で補完し、Pydantic モデルに変換して返す。"""
        response = self._client.beta.chat.completions.parse(
            model=str(model),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format=response_format,
        )
        parsed = response.choices[0].message.parsed
        if parsed is None:
            raise ValueError(f"OpenAI からの構造化レスポンスが None でした。model={model}")
        logger.debug("completion model=%s type=%s", model, response_format.__name__)
        return LLMOutput(result=parsed)


# OpenAILLMClient が LLMClient Protocol を満たすことを静的チェック用に明示
_: LLMClient = OpenAILLMClient.__new__(OpenAILLMClient)  # type: ignore[assignment]
