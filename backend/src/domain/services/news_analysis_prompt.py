"""ニュース分析プロンプトサービス。

「ニュースをどのように分析するか」というドメイン知識をここに集約する。
LLM プロンプトテンプレートはドメイン知識であり、UseCase 層にハードコードすべきではない。

将来的にプロンプトを DB や設定ファイルで管理する場合も、
このサービスをインターフェースに変えるだけで済む。
"""

from __future__ import annotations


class NewsAnalysisPromptService:
    """ニュース分析用 LLM プロンプトを生成するドメインサービス。"""

    SYSTEM_PROMPT: str = """\
You are a crypto market analyst. Given a news article, output a structured analysis.

Evaluate:
- direction: price direction (bullish / bearish / neutral)
- confidence: certainty score 0.0–1.0
- novelty: how new is this information (low=rehash, normal=known trend, high=first report)
- market_scope: impact range (single_asset / exchange_specific / macro / regulation)
- event_type: classify the event (regulation / hack_exploit / etf_approval / partnership /
              upgrade_fork / market_general / none)
- reasoning: brief explanation of your judgment (1–3 sentences, English)

Be concise and precise. Do not speculate beyond the article content.
"""

    @staticmethod
    def build_user_prompt(title: str, summary: str | None, source: str) -> str:
        """ユーザープロンプトを組み立てる。

        Args:
            title: 記事タイトル。
            summary: 記事要約。None の場合はプレースホルダーを使う。
            source: ニュースソース名。

        Returns:
            LLM に渡すユーザープロンプト文字列。
        """
        body = summary or "(no summary provided)"
        return f"Source: {source}\nTitle: {title}\n\nSummary:\n{body}"
