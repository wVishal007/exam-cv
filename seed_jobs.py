#!/usr/bin/env python3
"""Seed the database with sample job listings for demo purposes."""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database.db import engine
from sqlalchemy import text

SAMPLE_JOBS = [
    {
        "search_id": None,
        "board": "indeed",
        "board_job_id": "indeed_sample_1",
        "title": "Senior Python Developer",
        "company": "TechCorp Inc",
        "location": "San Francisco, CA",
        "description": "We are looking for a Senior Python Developer to join our growing team. You will work on building scalable backend services using Python, FastAPI, and PostgreSQL. Experience with AWS, Docker, and Kubernetes is a plus.",
        "apply_url": "https://indeed.com/viewjob?jk=sample1",
        "skills": ["Python", "FastAPI", "PostgreSQL", "AWS", "Docker", "Kubernetes"],
        "salary_min": 140,
        "salary_max": 180,
        "job_type": "full-time",
        "is_remote": True,
        "scrape_status": "success",
    },
    {
        "search_id": None,
        "board": "indeed",
        "board_job_id": "indeed_sample_2",
        "title": "Frontend React Engineer",
        "company": "StartupXYZ",
        "location": "New York, NY",
        "description": "Join our frontend team to build beautiful, responsive user interfaces. You'll work with React, TypeScript, and modern CSS. Experience with Next.js and Tailwind CSS is preferred.",
        "apply_url": "https://indeed.com/viewjob?jk=sample2",
        "skills": ["React", "TypeScript", "Next.js", "Tailwind CSS", "CSS"],
        "salary_min": 120,
        "salary_max": 160,
        "job_type": "full-time",
        "is_remote": False,
        "scrape_status": "success",
    },
    {
        "search_id": None,
        "board": "glassdoor",
        "board_job_id": "glassdoor_sample_1",
        "title": "DevOps Engineer",
        "company": "CloudScale",
        "location": "Austin, TX",
        "description": "We're looking for a DevOps Engineer to help us scale our infrastructure. You'll work with AWS, Terraform, Kubernetes, and CI/CD pipelines. Strong Linux and scripting skills required.",
        "apply_url": "https://glassdoor.com/job/sample1",
        "skills": ["AWS", "Terraform", "Kubernetes", "Docker", "Linux", "Python"],
        "salary_min": 130,
        "salary_max": 170,
        "job_type": "full-time",
        "is_remote": True,
        "scrape_status": "success",
    },
    {
        "search_id": None,
        "board": "glassdoor",
        "board_job_id": "glassdoor_sample_2",
        "title": "Data Scientist",
        "company": "DataDriven Inc",
        "location": "Seattle, WA",
        "description": "We're hiring a Data Scientist to build ML models for our recommendation engine. Experience with Python, PyTorch, SQL, and big data tools (Spark, Hadoop) is required.",
        "apply_url": "https://glassdoor.com/job/sample2",
        "skills": ["Python", "PyTorch", "SQL", "Spark", "Machine Learning"],
        "salary_min": 150,
        "salary_max": 200,
        "job_type": "full-time",
        "is_remote": False,
        "scrape_status": "success",
    },
    {
        "search_id": None,
        "board": "wellfound",
        "board_job_id": "wellfound_sample_1",
        "title": "Full Stack Engineer",
        "company": "StartupABC",
        "location": "Remote",
        "description": "Early-stage startup looking for a Full Stack Engineer to help build our MVP. You'll work across the stack with React, Node.js, and PostgreSQL. Equity package included.",
        "apply_url": "https://wellfound.com/jobs/sample1",
        "skills": ["React", "Node.js", "PostgreSQL", "TypeScript", "AWS"],
        "salary_min": 100,
        "salary_max": 140,
        "job_type": "full-time",
        "is_remote": True,
        "scrape_status": "success",
    },
    {
        "search_id": None,
        "board": "wellfound",
        "board_job_id": "wellfound_sample_2",
        "title": "Backend Engineer (Go)",
        "company": "FinTechStart",
        "location": "Chicago, IL",
        "description": "We're building the next generation of payment infrastructure. Looking for a Backend Engineer with strong Go experience. You'll work on high-throughput APIs and distributed systems.",
        "apply_url": "https://wellfound.com/jobs/sample2",
        "skills": ["Go", "PostgreSQL", "Redis", "gRPC", "Kubernetes"],
        "salary_min": 130,
        "salary_max": 170,
        "job_type": "full-time",
        "is_remote": False,
        "scrape_status": "success",
    },
]


def seed_jobs():
    with engine.begin() as conn:
        # Clear existing sample jobs (optional - comment out to keep existing)
        conn.execute(text("DELETE FROM job_listings WHERE board_job_id LIKE '%_sample_%'"))

        for job in SAMPLE_JOBS:
            conn.execute(
                text("""
                    INSERT INTO job_listings (
                        search_id, board, board_job_id, title, company, location,
                        description, apply_url, skills, salary_min, salary_max,
                        job_type, is_remote, scrape_status, last_scraped_at
                    ) VALUES (
                        :search_id, :board, :board_job_id, :title, :company, :location,
                        :description, :apply_url, :skills, :salary_min, :salary_max,
                        :job_type, :is_remote, :scrape_status, CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (board, board_job_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        company = EXCLUDED.company,
                        location = EXCLUDED.location,
                        description = EXCLUDED.description,
                        apply_url = EXCLUDED.apply_url,
                        skills = EXCLUDED.skills,
                        salary_min = EXCLUDED.salary_min,
                        salary_max = EXCLUDED.salary_max,
                        job_type = EXCLUDED.job_type,
                        is_remote = EXCLUDED.is_remote,
                        scrape_status = EXCLUDED.scrape_status,
                        last_scraped_at = EXCLUDED.last_scraped_at
                """),
                {
                    **job,
                    "skills": job["skills"],
                }
            )

        print(f"Seeded {len(SAMPLE_JOBS)} sample jobs")


if __name__ == "__main__":
    seed_jobs()