from pydantic import BaseModel, ConfigDict, Field


class LeadLagConfig(BaseModel):
    """日米業種リードラグ戦略のハイパーパラメータ。

    論文: 部分空間正則化付き主成分分析を用いた日米業種リードラグ投資戦略
    デフォルト値は論文の実験設定に準拠している。
    """

    model_config = ConfigDict(frozen=True)

    window_days: int = Field(
        default=60,
        gt=0,
        description=(
            "ローリング推定ウィンドウ長 L (営業日)。"
            "相関行列 C_t をこの長さの過去リターンから計算する。"
            "論文では L=60 を使用。"
        ),
    )
    n_factors: int = Field(
        default=3,
        gt=0,
        description=(
            "使用する因子数 K。"
            "固有ベクトルの上位 K 本を使ってシグナルを構成する。"
            "論文では K=3 (グローバル / 国スプレッド / シクリカル-ディフェンシブ)。"
        ),
    )
    regularization: float = Field(
        default=0.9,
        ge=0.0,
        le=1.0,
        description=(
            "正則化強度 λ。"
            "C_t^reg = λ * C_0 + (1-λ) * C_t の混合比率。"
            "1.0 に近いほど事前部分空間 C_0 に強く縮約される。"
            "論文では λ=0.9 を使用。"
        ),
    )
    quantile: float = Field(
        default=0.3,
        gt=0.0,
        lt=0.5,
        description=(
            "ロング・ショートの分位点 q。"
            "シグナルスコア上位 q 割をロング、下位 q 割をショートする。"
            "論文では q=0.3 (3分位) を使用。"
        ),
    )
