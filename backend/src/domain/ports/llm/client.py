from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel, Field

from src.domain.enums import LLMModel

T = TypeVar("T", bound=BaseModel)


class LLMOutput(BaseModel, Generic[T]):
    result: T = Field(description="LLMのレスポンスを指定したPydanticモデルで構造化した結果")


class LLMClient(Protocol):
    def run_agent(
        self,
        system_prompt: str,
        user_prompt: str,
        model: LLMModel,
    ) -> str:
        """エージェントを実行し、結果のテキストを返す。"""
        ...

    def completion(
        self,
        system_prompt: str,
        user_prompt: str,
        response_format: type[T],
        model: LLMModel,
    ) -> LLMOutput[T]:
        """LLMでcompletionを行い、response_formatで指定したPydanticモデルで構造化して返す。"""
        ...
