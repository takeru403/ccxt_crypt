from pydantic import BaseModel, ConfigDict, Field, computed_field


class LPPLSResult(BaseModel):
    """LPPLSフィッティングの生の計算結果を表すValue Object。

    アルゴリズムの出力そのもの。業務文脈（asset_id, timeframe等）は持たない。
    永続化単位は LpplsStateEntity が担う。
    """

    model_config = ConfigDict(frozen=True)

    tc: float = Field(description="臨界時刻。バブル崩壊またはピークが予測される時刻（入力の times と同じ単位）")
    m: float = Field(description="べき乗則指数。0.1〜0.9 が妥当な範囲で、値が小さいほど崩壊直前の加速が急峻")
    omega: float = Field(description="対数周期角周波数。通常 6〜13 の範囲で、価格の振動サイクルの速さを表す")
    phi: float = Field(description="位相オフセット。対数周期振動の初期位相（ラジアン）")
    A: float = Field(description="tc 時点での対数価格の基準レベル")
    B: float = Field(description="べき乗則成長の振幅。負の値はバブル的な超加速成長を示す")
    C: float = Field(description="対数周期振動の振幅。絶対値が大きいほど振動が顕著")
    residual: float = Field(description="残差平方和。値が小さいほどモデルのフィット精度が高い")

    @computed_field
    @property
    def is_bubble(self) -> bool:
        """B < 0 かつ m が妥当な範囲であればバブル状態と判定"""
        return self.B < 0 and 0.1 < self.m < 0.9
