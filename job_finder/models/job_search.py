from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import Enum as SQLEnum

from job_finder.db.session import Base


class JobBoard(str, PyEnum):
    INDEED = "indeed"
    GLASSDOOR = "glassdoor"
    WELLFOUND = "wellfound"


class JobType(str, PyEnum):
    FULL_TIME = "full-time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"


class SearchFrequency(str, PyEnum):
    SIX_HOURS = "6h"
    TWENTY_FOUR_HOURS = "24h"


def _enum_values(enum_cls):
    return [member.value for member in enum_cls]


class JobSearch(Base):
    __tablename__ = "job_searches"

    search_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    keywords: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str] = mapped_column(Text, nullable=True, default="")
    remote: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    job_type: Mapped[JobType] = mapped_column(
        SQLEnum(JobType, values_callable=_enum_values), default=JobType.FULL_TIME, nullable=False
    )
    frequency: Mapped[SearchFrequency] = mapped_column(
        SQLEnum(SearchFrequency, values_callable=_enum_values), default=SearchFrequency.SIX_HOURS, nullable=False
    )
    last_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    listings: Mapped[list["JobListing"]] = relationship("JobListing", back_populates="search", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<JobSearch(id={self.search_id}, user_id={self.user_id}, keywords={self.keywords})>"


class JobListing(Base):
    __tablename__ = "job_listings"

    listing_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    search_id: Mapped[int] = mapped_column(ForeignKey("job_searches.search_id", ondelete="SET NULL"), nullable=True, index=True)
    board: Mapped[JobBoard] = mapped_column(
        SQLEnum(JobBoard, values_callable=_enum_values), nullable=False, index=True
    )
    board_job_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=True, default="")
    description: Mapped[str] = mapped_column(JSONB, default="", nullable=False)
    apply_url: Mapped[str] = mapped_column(String(500), nullable=True, default="")
    skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    salary_min: Mapped[int] = mapped_column(nullable=True)
    salary_max: Mapped[int] = mapped_column(nullable=True)
    job_type: Mapped[str] = mapped_column(String(50), nullable=True, default="")
    is_remote: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    scrape_status: Mapped[str] = mapped_column(String(50), default="success", nullable=False)
    last_scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    search: Mapped["JobSearch"] = relationship("JobSearch", back_populates="listings")

    __table_args__ = (
        Index("uq_job_listings_board_job_id", "board", "board_job_id", unique=True),
        Index("idx_job_listings_skills", "skills", postgresql_using="gin"),
        Index("idx_job_listings_location", "location"),
        Index("idx_job_listings_search", "search_id"),
        Index("idx_job_listings_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<JobListing(id={self.listing_id}, board={self.board}, title={self.title}, company={self.company})>"
