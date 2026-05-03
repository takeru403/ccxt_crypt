"""ニュース分析ドメインサービス。

NormalizedNewsEntity を受け取り、LLM で TradingSignal を返す。
プロンプトは同ディレクトリの prompt.yml で管理する。
"""

from __future__ import annotations

from pathlib import Path

from src.domain.entity.news.analysis import TradingSignal
from src.domain.entity.news.normalized_news import NormalizedNewsEntity
from src.domain.enums.llm_model import LLMModel
from src.domain.llm.common import load_prompts
from src.domain.ports.llm.client import LLMClient

_PROMPT_PATH = Path(__file__).parent / "prompt.yml"


class NewsAnalyst:
    """NormalizedNewsEntity を LLM で分析し TradingSignal を返すドメインサービス。"""

    def __init__(self, llm_client: LLMClient, model: LLMModel) -> None:
        self._llm = llm_client
        self._model = model
        self._prompts = load_prompts(_PROMPT_PATH)

    @property
    def model(self) -> LLMModel:
        return self._model

    def analyze(self, news: NormalizedNewsEntity) -> TradingSignal:
        """ニュース1件を分析して TradingSignal を返す。"""
        user_prompt = self._prompts["user"].format(
            source=news.source_name,
            title=news.title,
            summary=news.summary or "（要約なし）",
        )
        output = self._llm.completion(
            system_prompt=self._prompts["system"],
            user_prompt=user_prompt,
            response_format=TradingSignal,
            model=self._model,
        )
        return output.result
