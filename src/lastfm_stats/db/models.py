from uuid import UUID

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    Integer,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Recording(Base):
    __tablename__ = "recording"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    version_label: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str | None] = mapped_column(Text)
    mbid: Mapped[UUID | None] = mapped_column(unique=True)
    isrc: Mapped[str | None] = mapped_column(Text)
    release_year: Mapped[int | None] = mapped_column(Integer)


class Artist(Base):
    __tablename__ = "artist"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    sort_name: Mapped[str | None] = mapped_column(Text)
    mbid: Mapped[UUID | None] = mapped_column(unique=True)
    origin_country: Mapped[str | None] = mapped_column(CHAR(2))
    residence_country: Mapped[str | None] = mapped_column(CHAR(2))
    primary_language: Mapped[str | None] = mapped_column(Text)
    is_group: Mapped[bool | None] = mapped_column(Boolean)
