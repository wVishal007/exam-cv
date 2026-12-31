from typing import List

from app.scrapers.base import BaseScraper, ScrapedJob
from app.scrapers.indeed import IndeedScraper
from app.scrapers.glassdoor import GlassdoorScraper
from app.scrapers.wellfound import WellfoundScraper
from app.models.job_search import JobBoard

SCRAPER_REGISTRY = {
    JobBoard.INDEED: IndeedScraper,
    JobBoard.GLASSDOOR: GlassdoorScraper,
    JobBoard.WELLFOUND: WellfoundScraper,
}


def get_scraper(board: JobBoard) -> BaseScraper:
    scraper_class = SCRAPER_REGISTRY.get(board)
    if not scraper_class:
        raise ValueError(f"No scraper registered for board: {board}")
    return scraper_class()


def get_all_scrapers() -> List[BaseScraper]:
    return [cls() for cls in SCRAPER_REGISTRY.values()]


__all__ = [
    "BaseScraper",
    "ScrapedJob",
    "IndeedScraper",
    "GlassdoorScraper",
    "WellfoundScraper",
    "SCRAPER_REGISTRY",
    "get_scraper",
    "get_all_scrapers",
]