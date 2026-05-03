"""LLM プロンプトローダー。

YAML ファイルから system / user プロンプトを読み込むユーティリティ。

YAML 形式:
  system: |
    <システムプロンプト>
  user: |
    <ユーザープロンプト>
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml

PromptKey = Literal["system", "user"]


def load_prompt(path: Path | str, key: PromptKey) -> str:
    """指定した YAML ファイルから単一のプロンプトを返す。

    Args:
        path: prompt.yml へのパス。
        key: "system" または "user"。

    Returns:
        プロンプト文字列。

    Raises:
        KeyError: YAML に指定したキーが存在しない場合。
        FileNotFoundError: ファイルが存在しない場合。
    """
    data = _load_yaml(Path(path))
    if key not in data:
        raise KeyError(f"prompt.yml に '{key}' キーが見つかりません: {path}")
    return data[key]


def load_prompts(path: Path | str) -> dict[PromptKey, str]:
    """指定した YAML ファイルから system / user 両方のプロンプトを返す。

    Args:
        path: prompt.yml へのパス。

    Returns:
        {"system": ..., "user": ...} の辞書。存在するキーのみ含まれる。
    """
    return _load_yaml(Path(path))


def _load_yaml(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)
