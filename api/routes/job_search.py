from fastapi import APIRouter, Depends, HTTPException, Query, status
from typing import Optional

from api.routes.auth import get_current_user
from job_finder.services.job_search import (
    create_job_search,
    get_job_search,
    get_user_job_searches,
    update_job_search,
    delete_job_search,
    get_job_listings,
    get_job_listing,
    run_scraper_now,
)
from job_finder.models.job_search import JobBoard, JobType, SearchFrequency
from pydantic import BaseModel

router = APIRouter(prefix="/job-searches", tags=["job-searches"])


class JobSearchCreateRequest(BaseModel):
    keywords: str
    location: str = ""
    remote: bool = False
    job_type: JobType = JobType.FULL_TIME
    frequency: SearchFrequency = SearchFrequency.SIX_HOURS


class JobSearchUpdateRequest(BaseModel):
    keywords: Optional[str] = None
    location: Optional[str] = None
    remote: Optional[bool] = None
    job_type: Optional[JobType] = None
    frequency: Optional[SearchFrequency] = None


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_search(
    data: JobSearchCreateRequest,
    user_id: int = Depends(get_current_user),
):
    search = await create_job_search(
        user_id=user_id,
        keywords=data.keywords,
        location=data.location,
        remote=data.remote,
        job_type=data.job_type,
        frequency=data.frequency,
    )
    return search


@router.get("")
async def list_searches(user_id: int = Depends(get_current_user)):
    return await get_user_job_searches(user_id)


@router.get("/{search_id}")
async def get_search(
    search_id: int,
    user_id: int = Depends(get_current_user),
):
    search = await get_job_search(search_id, user_id)
    if not search:
        raise HTTPException(status_code=404, detail="Search not found")
    return search


@router.patch("/{search_id}")
async def update_search(
    search_id: int,
    data: JobSearchUpdateRequest,
    user_id: int = Depends(get_current_user),
):
    search = await update_job_search(
        search_id=search_id,
        user_id=user_id,
        keywords=data.keywords,
        location=data.location,
        remote=data.remote,
        job_type=data.job_type,
        frequency=data.frequency,
    )
    if not search:
        raise HTTPException(status_code=404, detail="Search not found")
    return search


@router.delete("/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_search(
    search_id: int,
    user_id: int = Depends(get_current_user),
):
    deleted = await delete_job_search(search_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Search not found")


@router.post("/{search_id}/run")
async def run_search_now(
    search_id: int,
    user_id: int = Depends(get_current_user),
):
    search = await get_job_search(search_id, user_id)
    if not search:
        raise HTTPException(status_code=404, detail="Search not found")

    new_count = await run_scraper_now(search_id, user_id)
    return {"message": f"Scrape completed. {new_count} new jobs found.", "new_jobs": new_count}


@router.get("/{search_id}/listings")
async def get_search_listings(
    search_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    user_id: int = Depends(get_current_user),
):
    search = await get_job_search(search_id, user_id)
    if not search:
        raise HTTPException(status_code=404, detail="Search not found")

    listings, total = await get_job_listings(
        user_id=user_id,
        search_id=search_id,
        page=page,
        per_page=per_page,
    )
    return {
        "listings": listings,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page,
    }


@router.get("/listings/all")
async def list_all_jobs(
    keywords: Optional[str] = Query(None),
    location: Optional[str] = Query(None),
    remote: Optional[bool] = Query(None),
    job_type: Optional[str] = Query(None),
    board: Optional[JobBoard] = Query(None),
    skills: Optional[str] = Query(None),
    salary_min: Optional[int] = Query(None),
    salary_max: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    user_id: int = Depends(get_current_user),
):
    skill_list = [s.strip() for s in skills.split(",") if s.strip()] if skills else None
    listings, total = await get_job_listings(
        user_id=user_id,
        keywords=keywords,
        location=location,
        remote=remote,
        job_type=job_type,
        board=board,
        skills=skill_list,
        salary_min=salary_min,
        salary_max=salary_max,
        page=page,
        per_page=per_page,
    )
    return {
        "listings": listings,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page,
    }


@router.get("/listings/{listing_id}")
async def get_listing(
    listing_id: int,
    user_id: int = Depends(get_current_user),
):
    listing = await get_job_listing(listing_id, user_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Job listing not found")
    return listing