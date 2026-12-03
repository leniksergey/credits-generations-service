from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Account(Base):
    __tablename__ = "accounts"
    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    balance: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (CheckConstraint("balance >= 0", name="balance_non_negative"),)


class Generation(Base):
    __tablename__ = "generations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("accounts.user_id"), index=True)
    status: Mapped[str] = mapped_column(String, default="pending")  # pending | done | failed
    cost: Mapped[int] = mapped_column(Integer)


class Operation(Base):
    __tablename__ = "operations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("accounts.user_id"), index=True)
    kind: Mapped[str] = mapped_column(String)  # topup | charge | refund
    amount: Mapped[int] = mapped_column(Integer)  # со знаком: charge < 0
    payment_id: Mapped[str | None] = mapped_column(String, unique=True)
    generation_id: Mapped[int | None] = mapped_column(ForeignKey("generations.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    # по одному списанию и одному возврату на генерацию — защита на уровне БД
    __table_args__ = (UniqueConstraint("generation_id", "kind", name="one_op_per_generation"),)
