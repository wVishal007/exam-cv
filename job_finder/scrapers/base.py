import asyncio
import hashlib
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional
from urllib.parse import urljoin, urlparse, parse_qs

import httpx
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type

from config.settings import settings
from job_finder.models.job_search import JobBoard

logger = logging.getLogger(__name__)


def stable_job_id(board: str, *parts: str) -> str:
    """Build a deterministic board job id (unlike hash(), stable across processes)."""
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]
    return f"{board}_{digest}"


@dataclass
class ScrapedJob:
    """Normalized job data from a scraper."""
    board_job_id: str
    title: str
    company: str
    location: str
    description: str
    apply_url: str
    skills: List[str]
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    job_type: str = ""
    is_remote: bool = False


class BaseScraper(ABC):
    """Base class for job board scrapers."""

    board: JobBoard
    base_url: str

    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.SCRAPER_REQUEST_TIMEOUT),
            headers={"User-Agent": settings.SCRAPER_USER_AGENT},
            follow_redirects=True,
        )
        self._rate_limiter = asyncio.Semaphore(1)
        self._last_request_time = 0.0

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()

    @abstractmethod
    def get_seed_urls(self, keywords: str, location: str = "", remote: bool = False) -> List[str]:
        """Generate seed URLs for the given search criteria."""
        pass

    @abstractmethod
    def parse_job_cards(self, html: str, base_url: str) -> List[ScrapedJob]:
        """Parse job listings from HTML."""
        pass

    @abstractmethod
    def parse_job_detail(self, html: str, url: str) -> Optional[ScrapedJob]:
        """Parse a single job detail page."""
        pass

    @retry(
        wait=wait_exponential_jitter(initial=settings.SCRAPER_BASE_DELAY, max=settings.SCRAPER_MAX_DELAY),
        stop=stop_after_attempt(settings.SCRAPER_MAX_RETRIES),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError)),
        reraise=True,
    )
    async def _fetch(self, url: str) -> Optional[str]:
        """Fetch a URL with rate limiting and retry logic."""
        async with self._rate_limiter:
            now = asyncio.get_event_loop().time()
            elapsed = now - self._last_request_time
            min_interval = 1.0 / settings.SCRAPER_RATE_LIMIT_PER_DOMAIN
            if elapsed < min_interval:
                await asyncio.sleep(min_interval - elapsed)

            try:
                response = await self.client.get(url)
                response.raise_for_status()
                self._last_request_time = asyncio.get_event_loop().time()
                return response.text
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    await asyncio.sleep(5.0)
                raise
            except Exception as e:
                logger.warning(f"Fetch failed for {url}: {e}")
                raise

    async def check_robots_txt(self) -> bool:
        """Check if scraping is allowed by robots.txt."""
        try:
            parsed = urlparse(self.base_url)
            robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
            response = await self.client.get(robots_url)
            if response.status_code == 200:
                return "Disallow: /jobs" not in response.text and "Disallow: /search" not in response.text
        except Exception:
            pass
        return True

    def extract_skills(self, text: str) -> List[str]:
        """Extract known skills from job text."""
        skills_keywords = [
            "python", "javascript", "typescript", "react", "vue", "angular", "svelte",
            "node", "nodejs", "express", "fastapi", "django", "flask", "spring",
            "java", "kotlin", "scala", "go", "golang", "rust", "c++", "c#", "dotnet",
            "sql", "postgresql", "mysql", "mongodb", "redis", "elasticsearch",
            "docker", "kubernetes", "k8s", "aws", "gcp", "azure", "terraform",
            "kafka", "rabbitmq", "grpc", "graphql", "rest", "microservices",
            "ci/cd", "github actions", "gitlab", "jenkins", "linux", "bash",
            "machine learning", "ml", "ai", "pytorch", "tensorflow", "pandas",
            "data", "analytics", "etl", "spark", "hadoop", "airflow", "dbt",
        ]
        text_lower = text.lower()
        found = []
        for skill in skills_keywords:
            if re.search(rf"\b{re.escape(skill)}\b", text_lower):
                found.append(skill.title() if " " not in skill else skill.upper())
        return list(set(found))

    def clean_text(self, text: str) -> str:
        """Clean and normalize text."""
        if not text:
            return ""
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def extract_salary(self, text: str) -> tuple[Optional[int], Optional[int]]:
        """Extract salary range from text. Returns (min, max) in thousands."""
        patterns = [
            r"\$?(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*[kK]\s*[-–—]\s*\$?(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*[kK]",
            r"\$?(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*[-–—]\s*\$?(\d{1,3}(?:,\d{3})*(?:\.\d+)?)(?:\s*[kK])?",
            r"(\d{2,3})\s*[-–—]\s*(\d{2,3})\s*[kK]",
        ]
        text_clean = text.replace(",", "")
        for pattern in patterns:
            match = re.search(pattern, text_clean)
            if match:
                try:
                    min_val = float(match.group(1))
                    max_val = float(match.group(2))
                    if min_val > 1000:
                        min_val = min_val / 1000
                    if max_val > 1000:
                        max_val = max_val / 1000
                    return int(min_val), int(max_val)
                except (ValueError, IndexError):
                    continue
        return None, None

    def detect_job_type(self, text: str) -> str:
        """Detect job type from description."""
        text_lower = text.lower()
        if any(w in text_lower for w in ["intern", "internship", "co-op", "coop"]):
            return "internship"
        if any(w in text_lower for w in ["contract", "contractor", "freelance", "temporary", "temp"]):
            return "contract"
        return "full-time"

    def detect_remote(self, text: str, location: str) -> bool:
        """Detect if job is remote."""
        text_lower = (text + " " + location).lower()
        remote_keywords = ["remote", "work from home", "wfh", "distributed", "anywhere", "telecommute"]
        return any(kw in text_lower for kw in remote_keywords)

    async def scrape_search(self, keywords: str, location: str = "", remote: bool = False) -> List[ScrapedJob]:
        """Main entry point: scrape jobs for a search."""
        if not await self.check_robots_txt():
            logger.warning(f"{self.board}: robots.txt disallows scraping")
            return []

        all_jobs = []
        seed_urls = self.get_seed_urls(keywords, location, remote)

        for url in seed_urls:
            try:
                html = await self._fetch(url)
                if not html:
                    continue

                jobs = self.parse_job_cards(html, url)
                all_jobs.extend(jobs)

                await asyncio.sleep(0.5)
            except Exception as e:
                logger.error(f"{self.board}: Failed to scrape {url}: {e}")
                continue

        seen = set()
        unique_jobs = []
        for job in all_jobs:
            if job.board_job_id not in seen:
                seen.add(job.board_job_id)
                unique_jobs.append(job)

        logger.info(f"{self.board}: Scraped {len(unique_jobs)} unique jobs for '{keywords}'")
        return unique_jobs

    def to_job_model(self, scraped: ScrapedJob, search_id: Optional[int] = None):
        """Convert ScrapedJob to SQLAlchemy Job model."""
        from job_finder.models.job_search import JobListing, JobBoard
        return JobListing(
            search_id=search_id,
            board=self.board,
            board_job_id=scraped.board_job_id,
            title=scraped.title[:255],
            company=scraped.company[:255],
            location=scraped.location[:255],
            description=scraped.description,
            apply_url=scraped.apply_url[:500],
            skills=scraped.skills,
            salary_min=scraped.salary_min,
            salary_max=scraped.salary_max,
            job_type=scraped.job_type,
            is_remote=scraped.is_remote,
            scrape_status="success",
            last_scraped_at=datetime.now(timezone.utc),
        )