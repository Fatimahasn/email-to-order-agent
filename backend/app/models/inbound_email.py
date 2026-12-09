from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.order import Order


class InboundEmail(Base):
    __tablename__ = "inbound_emails"
    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('pending','processed','skipped','failed')",
            name="processing_status_valid",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[str] = mapped_column(Text, unique=True)
    sender: Mapped[str] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processing_status: Mapped[str] = mapped_column(
        Text, server_default="pending", index=True
    )
    processing_attempts: Mapped[int] = mapped_column(server_default="0")
    processing_note: Mapped[str | None] = mapped_column(Text)

    order: Mapped[Optional["Order"]] = relationship(back_populates="email")