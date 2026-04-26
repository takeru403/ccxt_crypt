from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base

if TYPE_CHECKING:
    from .asset import Asset


class LpplsState(Base):
    __tablename__ = "lppls_states"
    __table_args__ = (Index("idx_lppls_asset_ts", "asset_id", "computed_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(5), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
    window_start: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)

    # フィッティング結果
    bubble_confidence: Mapped[float | None] = mapped_column(Numeric(5, 4))
    tc_estimate: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    oscillation_phase: Mapped[float | None] = mapped_column(Numeric(8, 4))
    fit_residual: Mapped[float | None] = mapped_column(Numeric(12, 8))
    params: Mapped[dict | None] = mapped_column(JSONB)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    asset: Mapped["Asset"] = relationship(back_populates="lppls_states")
