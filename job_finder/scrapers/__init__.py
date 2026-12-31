from typing import List

from job_finder.scrapers.base import BaseScraper, ScrapedJob
from job_finder.scrapers.indeed import IndeedScraper
from job_finder.scrapers.glassdoor import GlassdoorScraper
from job_finder.scrapers.wellfound import WellfoundScraper
from job_finder.models.job_search import JobBoard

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