from pydantic import BaseModel, ConfigDict, Field, computed_field


class LeadLagResult(BaseModel):
    """部分空間正則化 PCA によるリードラグシグナルの計算結果を表すValue Object。

    論文の記号との対応:
      signal_scores  ← z_{J,t+1}  日本側の予測シグナルベクトル (N_JP,)
      factor_scores  ← f_t        共通因子スコア (K,)
      weights        ← w_{j,t}    等ウェイト L/S ポートフォリオウェイト (N_JP,)

    jp_asset_ids, signal_scores, weights はすべて同じ順序で対応する。
    """

    model_config = ConfigDict(frozen=True)

    jp_asset_ids: tuple[int, ...] = Field(
        description="日本セクターのアセットID列。signal_scores / weights と順序が一致する。"
    )
    signal_scores: tuple[float, ...] = Field(
        description=(
            "日本側予測シグナルスコア z_{J,t+1}。値が大きいほど翌日の Open-to-Close リターンが高いと予測される。"
        )
    )
    weights: tuple[float, ...] = Field(
        description=(
            "等ウェイト L/S ポートフォリオのウェイト。上位 q 割が +1/n_long、下位 q 割が -1/n_short、それ以外は 0。"
        )
    )
    factor_scores: tuple[float, ...] = Field(
        description=(
            "共通因子スコア f_t = V_{U,t}^{(K)T} z_{U,t}。"
            "米国セクターの当日ショックを K 次元の共通モードに圧縮した表現。"
        )
    )
    long_asset_ids: tuple[int, ...] = Field(description="ロングポジションを取る日本セクターのアセットID。")
    short_asset_ids: tuple[int, ...] = Field(description="ショートポジションを取る日本セクターのアセットID。")

    @computed_field
    @property
    def n_long(self) -> int:
        """ロングポジションを取るセクター数。"""
        return len(self.long_asset_ids)

    @computed_field
    @property
    def n_short(self) -> int:
        """ショートポジションを取るセクター数。"""
        return len(self.short_asset_ids)

    @computed_field
    @property
    def signal_dispersion(self) -> float:
        """シグナルスコアの標準偏差。値が小さい場合はシグナルが弱く信頼性が低い。"""
        if len(self.signal_scores) < 2:
            return 0.0
        mean = sum(self.signal_scores) / len(self.signal_scores)
        variance = sum((s - mean) ** 2 for s in self.signal_scores) / len(self.signal_scores)
        return variance**0.5
