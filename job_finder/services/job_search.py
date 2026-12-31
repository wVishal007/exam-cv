import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from enum import Enum as PyEnum

from database.db import engine, text
from job_finder.models.job_search import JobBoard, JobType, SearchFrequency
from job_finder.scrapers import get_all_scrapers

logger = logging.getLogger(__name__)


def _job_search_to_dict(row) -> dict:
    return {
        "search_id": row.search_id,
        "user_id": row.user_id,
        "keywords": row.keywords,
        "location": row.location,
        "remote": row.remote,
        "job_type": row.job_type,
        "frequency": row.frequency,
        "last_run_at": row.last_run_at,
        "created_at": row.created_at,
        "listings_count": row.get("listings_count", 0) or 0,
    }


def _job_listing_to_dict(row) -> dict:
    return {
        "listing_id": row.listing_id,
        "search_id": row.search_id,
        "board": row.board,
        "board_job_id": row.board_job_id,
        "title": row.title,
        "company": row.company,
        "location": row.location,
        "description": row.description,
        "apply_url": row.apply_url,
        "skills": row.skills,
        "salary_min": row.salary_min,
        "salary_max": row.salary_max,
        "job_type": row.job_type,
        "is_remote": row.is_remote,
        "scrape_status": row.scrape_status,
        "last_scraped_at": row.last_scraped_at,
        "created_at": row.created_at,
    }


async def create_job_search(
    user_id: int,
    keywords: str,
    location: str = "",
    remote: bool = False,
    job_type: JobType = JobType.FULL_TIME,
    frequency: SearchFrequency = SearchFrequency.SIX_HOURS,
) -> dict:
    with engine.begin() as conn:
        result = conn.execute(
            text("""
                INSERT INTO job_searches (user_id, keywords, location, remote, job_type, frequency)
                VALUES (:u, :k, :l, :r, :jt, :f)
                RETURNING search_id, user_id, keywords, location, remote, job_type, frequency, last_run_at, created_at
            """),
            {"u": user_id, "k": keywords.strip(), "l": location.strip() if location else "", "r": remote, "jt": job_type.value, "f": frequency.value},
        )
        row = result.mappings().first()
    return _job_search_to_dict(row)


_LISTINGS_COUNT_SQL = """(
                SELECT COUNT(*) FROM job_listings jl WHERE jl.search_id = js.search_id
            ) AS listings_count"""


async def get_job_search(search_id: int, user_id: int) -> Optional[dict]:
    with engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT js.*, {_LISTINGS_COUNT_SQL} FROM job_searches js WHERE js.search_id = :s AND js.user_id = :u"),
            {"s": search_id, "u": user_id},
        ).mappings().first()
    return _job_search_to_dict(row) if row else None


async def get_user_job_searches(user_id: int) -> List[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT js.*, {_LISTINGS_COUNT_SQL} FROM job_searches js WHERE js.user_id = :u ORDER BY js.created_at DESC"),
            {"u": user_id},
        ).mappings().all()
    return [_job_search_to_dict(r) for r in rows]


async def update_job_search(search_id: int, user_id: int, **kwargs) -> Optional[dict]:
    allowed = {"keywords", "location", "remote", "job_type", "frequency"}
    updates = {
        k: (v.value if isinstance(v, PyEnum) else v)
        for k, v in kwargs.items()
        if k in allowed and v is not None
    }
    if not updates:
        return await get_job_search(search_id, user_id)

    set_clause = ", ".join(f"{k} = :{k}" for k in updates)
    updates["s"] = search_id
    updates["u"] = user_id

    with engine.begin() as conn:
        result = conn.execute(
            text(f"UPDATE job_searches SET {set_clause} WHERE search_id = :s AND user_id = :u"),
            updates,
        )
        if result.rowcount == 0:
            return None
    return await get_job_search(search_id, user_id)


async def delete_job_search(search_id: int, user_id: int) -> bool:
    with engine.begin() as conn:
        result = conn.execute(
            text("DELETE FROM job_searches WHERE search_id = :s AND user_id = :u"),
            {"s": search_id, "u": user_id},
        )
    return result.rowcount > 0


async def update_search_last_run(search_id: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE job_searches SET last_run_at = CURRENT_TIMESTAMP WHERE search_id = :s"),
            {"s": search_id},
        )


async def get_job_listings(
    user_id: int,
    search_id: Optional[int] = None,
    keywords: Optional[str] = None,
    location: Optional[str] = None,
    remote: Optional[bool] = None,
    job_type: Optional[str] = None,
    board: Optional[JobBoard] = None,
    skills: Optional[List[str]] = None,
    salary_min: Optional[int] = None,
    salary_max: Optional[int] = None,
    page: int = 1,
    per_page: int = 20,
) -> Tuple[List[dict], int]:
    conditions = ["jl.search_id IN (SELECT search_id FROM job_searches WHERE user_id = :u)"]
    params = {"u": user_id, "limit": per_page, "offset": (page - 1) * per_page}

    if search_id is not None:
        conditions.append("jl.search_id = :search_id")
        params["search_id"] = search_id

    if keywords:
        kw = f"%{keywords.lower()}%"
        conditions.append("(jl.title ILIKE :kw OR jl.company ILIKE :kw OR jl.description::text ILIKE :kw)")
        params["kw"] = kw

    if location:
        loc = f"%{location.lower()}%"
        conditions.append("jl.location ILIKE :loc")
        params["loc"] = loc

    if remote is not None:
        conditions.append("jl.is_remote = :remote")
        params["remote"] = remote

    if job_type:
        conditions.append("jl.job_type ILIKE :jt")
        params["jt"] = f"%{job_type}%"

    if board:
        conditions.append("jl.board = :board")
        params["board"] = board.value

    if skills:
        for i, skill in enumerate(skills):
            conditions.append(f"jl.skills @> CAST(:skill{i} AS jsonb)")
            params[f"skill{i}"] = json.dumps([skill])

    if salary_min is not None:
        conditions.append("(jl.salary_min >= :sm OR jl.salary_max >= :sm)")
        params["sm"] = salary_min

    if salary_max is not None:
        conditions.append("COALESCE(jl.salary_max, jl.salary_min) <= :smx")
        params["smx"] = salary_max

    where_clause = " AND ".join(conditions)

    with engine.connect() as conn:
        total_row = conn.execute(
            text(f"SELECT COUNT(*) FROM job_listings jl WHERE {where_clause}"),
            params,
        ).scalar_one()

        rows = conn.execute(
            text(f"""
                SELECT jl.* FROM job_listings jl
                WHERE {where_clause}
                ORDER BY jl.created_at DESC
                LIMIT :limit OFFSET :offset
            """),
            params,
        ).mappings().all()

    return [_job_listing_to_dict(r) for r in rows], total_row or 0


async def get_job_listing(listing_id: int, user_id: int) -> Optional[dict]:
    with engine.connect() as conn:
        row = conn.execute(
            text("""
                SELECT jl.* FROM job_listings jl
                JOIN job_searches js ON js.search_id = jl.search_id
                WHERE jl.listing_id = :lid AND js.user_id = :u
            """),
            {"lid": listing_id, "u": user_id},
        ).mappings().first()
    return _job_listing_to_dict(row) if row else None


async def run_scraper_for_search(search: dict) -> int:
    keywords = search["keywords"]
    location = search["location"]
    remote = search["remote"]

    all_scraped_jobs = []

    scrapers = get_all_scrapers()
    try:
        results = await asyncio.gather(
            *(scraper.scrape_search(keywords, location, remote) for scraper in scrapers),
            return_exceptions=True,
        )
    finally:
        await asyncio.gather(*(scraper.client.aclose() for scraper in scrapers), return_exceptions=True)
    for scraper, result in zip(scrapers, results):
        if isinstance(result, Exception):
            logger.error(f"Scraper {scraper.board} failed: {result}")
        else:
            all_scraped_jobs.extend(result)

    if not all_scraped_jobs:
        logger.info(f"No jobs found for search {search['search_id']}: '{keywords}'")
        return 0

    new_count = 0
    with engine.begin() as conn:
        for scraped in all_scraped_jobs:
            board_str = scraped.board_job_id.split("_")[0]
            try:
                board = JobBoard(board_str)
            except ValueError:
                board = JobBoard.INDEED

            existing = conn.execute(
                text("SELECT 1 FROM job_listings WHERE board = :b AND board_job_id = :jid"),
                {"b": board.value, "jid": scraped.board_job_id},
            ).first()
            if existing:
                continue

            conn.execute(
                text("""
                    INSERT INTO job_listings (
                        search_id, board, board_job_id, title, company, location,
                        description, apply_url, skills, salary_min, salary_max,
                        job_type, is_remote, scrape_status, last_scraped_at
                    ) VALUES (
                        :search_id, :board, :board_job_id, :title, :company, :location,
                        CAST(:description AS jsonb), :apply_url, CAST(:skills AS jsonb),
                        :salary_min, :salary_max,
                        :job_type, :is_remote, :scrape_status, :last_scraped_at
                    )
                """),
                {
                    "search_id": search["search_id"],
                    "board": board.value,
                    "board_job_id": scraped.board_job_id,
                    "title": scraped.title[:255],
                    "company": scraped.company[:255],
                    "location": (scraped.location or "")[:255],
                    "description": json.dumps(scraped.description or ""),
                    "apply_url": (scraped.apply_url or "")[:500],
                    "skills": json.dumps(scraped.skills or []),
                    "salary_min": scraped.salary_min,
                    "salary_max": scraped.salary_max,
                    "job_type": scraped.job_type,
                    "is_remote": scraped.is_remote,
                    "scrape_status": "success",
                    "last_scraped_at": datetime.now(timezone.utc),
                },
            )
            new_count += 1

    if new_count > 0:
        logger.info(f"Added {new_count} new jobs for search {search['search_id']}")

    return new_count


async def run_all_searches() -> int:
    total_new = 0
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT * FROM job_searches WHERE frequency IS NOT NULL")
        ).mappings().all()
    searches = [_job_search_to_dict(r) for r in rows]

    for search in searches:
        try:
            new_count = await run_scraper_for_search(search)
            total_new += new_count
            await update_search_last_run(search["search_id"])
            await asyncio.sleep(2)
        except Exception as e:
            logger.error(f"Failed to run scraper for search {search['search_id']}: {e}")

    logger.info(f"Scheduled scrape complete: {total_new} new jobs total")
    return total_new


async def run_scraper_now(search_id: int, user_id: int) -> int:
    search = await get_job_search(search_id, user_id)
    if not search:
        raise ValueError(f"Search {search_id} not found")
    return await run_scraper_for_search(search)