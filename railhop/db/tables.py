"""Database schema: every PostgreSQL table, written as SQLAlchemy classes.

There are two groups of tables:

  Timetable  stations, services, trains, stop_times, feed_info
             Filled by scripts/import_timetable.py and read once when the app starts.
             The search never queries these per request; it runs on the in-memory copy
             (see models/connections.py), because one search touches up to 570,000
             connections and a database round trip per connection would be far too slow.
             The database is the durable source of truth, not the hot path.

  Users      users, saved_trips, search_log
             Small rows written by people using the app.

Design notes
  * Times are stored as minutes after midnight of the train's first day, not as TIME.
    A train that left yesterday reaches its next station at 25:10, which TIME cannot hold.
  * stop_times uses a composite primary key (train_id, stop_sequence): a train can only
    be at one position in its own route once, and the key doubles as the index we read by.
  * Foreign keys use ON DELETE CASCADE where the child means nothing without its parent
    (a stop without its train, a saved trip without its user), and SET NULL for the
    search log so analytics survive a deleted account.
  * Email is unique case-insensitively through a unique index on lower(email).
"""
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer,
    SmallInteger, String, UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------- timetable

class FeedInfoRow(Base):
    """Which timetable snapshot is loaded. One row; the importer replaces it."""
    __tablename__ = "feed_info"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(40))
    valid_from: Mapped[str] = mapped_column(String(8))
    valid_to: Mapped[str] = mapped_column(String(8))
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StationRow(Base):
    __tablename__ = "stations"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True)  # e.g. CNGR, the natural key
    name: Mapped[str] = mapped_column(String(80))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)

    __table_args__ = (
        CheckConstraint("lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180", name="station_coords_valid"),
    )


class ServiceRow(Base):
    """A running pattern: which weekdays, between which dates. Many trains share one."""
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    mon: Mapped[bool] = mapped_column(Boolean)
    tue: Mapped[bool] = mapped_column(Boolean)
    wed: Mapped[bool] = mapped_column(Boolean)
    thu: Mapped[bool] = mapped_column(Boolean)
    fri: Mapped[bool] = mapped_column(Boolean)
    sat: Mapped[bool] = mapped_column(Boolean)
    sun: Mapped[bool] = mapped_column(Boolean)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)

    __table_args__ = (CheckConstraint("start_date <= end_date", name="service_dates_ordered"),)


class TrainRow(Base):
    __tablename__ = "trains"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(12), unique=True)  # e.g. 19577
    name: Mapped[str] = mapped_column(String(120))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), index=True)

    service: Mapped[ServiceRow] = relationship()
    stops: Mapped[list["StopTimeRow"]] = relationship(
        back_populates="train", order_by="StopTimeRow.stop_sequence", cascade="all, delete-orphan")


class StopTimeRow(Base):
    """One train calling at one station. The biggest table (about 196,000 rows)."""
    __tablename__ = "stop_times"

    train_id: Mapped[int] = mapped_column(ForeignKey("trains.id", ondelete="CASCADE"), primary_key=True)
    stop_sequence: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    arrival_min: Mapped[int] = mapped_column(Integer)
    departure_min: Mapped[int] = mapped_column(Integer)

    train: Mapped[TrainRow] = relationship(back_populates="stops")

    __table_args__ = (
        CheckConstraint("arrival_min >= 0 AND departure_min >= arrival_min", name="stop_times_ordered"),
        # "which trains stop at Kayamkulam?" without scanning all 196k rows
        Index("ix_stop_times_station", "station_id"),
    )


# ---------------------------------------------------------------- users

class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))  # never the password itself
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    saved_trips: Mapped[list["SavedTripRow"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (Index("uq_users_email_lower", func.lower(email), unique=True),)


class SavedTripRow(Base):
    """A journey someone checks often, e.g. Chengannur to Ernakulam after 11:30 on weekdays."""
    __tablename__ = "saved_trips"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    origin_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    depart_after_min: Mapped[int] = mapped_column(SmallInteger)
    label: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[UserRow] = relationship(back_populates="saved_trips")
    origin: Mapped[StationRow] = relationship(foreign_keys=[origin_id])
    target: Mapped[StationRow] = relationship(foreign_keys=[target_id])

    __table_args__ = (
        UniqueConstraint("user_id", "origin_id", "target_id", "depart_after_min", name="uq_saved_trip"),
        CheckConstraint("origin_id <> target_id", name="saved_trip_distinct_ends"),
        CheckConstraint("depart_after_min BETWEEN 0 AND 1439", name="saved_trip_time_valid"),
    )


class SearchLogRow(Base):
    """Every search, for 'popular routes' and for deciding what is worth caching."""
    __tablename__ = "search_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    origin_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    travel_date: Mapped[date] = mapped_column(Date)
    results: Mapped[int] = mapped_column(SmallInteger)
    duration_ms: Mapped[float] = mapped_column(Float)
    searched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_search_log_route", "origin_id", "target_id"),)
