import re
from typing import List, Optional
from urllib.parse import urlencode, urljoin, urlparse, parse_qs

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from job_finder.scrapers.base import BaseScraper, ScrapedJob, stable_job_id
from job_finder.models.job_search import JobBoard


class IndeedScraper(BaseScraper):
    board = JobBoard.INDEED
    base_url = "https://www.indeed.com"

    def get_seed_urls(self, keywords: str, location: str = "", remote: bool = False) -> List[str]:
        params = {
            "q": keywords,
            "l": location if location else "",
            "fromage": "7",
            "sort": "date",
        }
        if remote:
            params["remotejob"] = "1"

        urls = []
        for start in [0, 10, 20]:
            p = params.copy()
            p["start"] = str(start)
            urls.append(f"{self.base_url}/jobs?{urlencode(p)}")
        return urls

    def parse_job_cards(self, html: str, base_url: str) -> List[ScrapedJob]:
        tree = HTMLParser(html)
        cards = tree.css(".job_seen_beacon, .resultContent, .slider_container .job_seen_beacon")
        jobs = []

        for card in cards:
            try:
                job = self._parse_card(card, base_url)
                if job:
                    jobs.append(job)
            except Exception:
                continue

        return jobs

    def _parse_card(self, card, base_url: str) -> Optional[ScrapedJob]:
        title_el = card.css_first("h2.jobTitle a span, h2 a span[title]")
        if not title_el:
            return None
        title = self.clean_text(title_el.text())

        company_el = card.css_first("[data-testid='company-name'], .companyName")
        company = self.clean_text(company_el.text()) if company_el else "Unknown"

        location_el = card.css_first("[data-testid='text-location'], .companyLocation")
        location = self.clean_text(location_el.text()) if location_el else ""

        link_el = card.css_first("h2.jobTitle a, .jcs-JobTitle a")
        apply_url = ""
        job_id = ""
        if link_el and link_el.attributes.get("href"):
            href = link_el.attributes["href"]
            apply_url = urljoin(base_url, href)
            job_id = self._extract_job_id(href)

        salary_el = card.css_first(".salary-snippet, .estimated-salary")
        salary_text = salary_el.text() if salary_el else ""
        salary_min, salary_max = self.extract_salary(salary_text)

        summary_el = card.css_first(".job-snippet, .jobMetaDataGroup")
        summary_text = summary_el.text() if summary_el else ""

        full_text = f"{title} {company} {location} {summary_text} {salary_text}"

        if not job_id:
            job_id = stable_job_id("indeed", title, company, location)

        return ScrapedJob(
            board_job_id=job_id,
            title=title,
            company=company,
            location=location,
            description=summary_text,
            apply_url=apply_url,
            skills=self.extract_skills(full_text),
            salary_min=salary_min,
            salary_max=salary_max,
            job_type=self.detect_job_type(full_text),
            is_remote=self.detect_remote(full_text, location),
        )

    def _extract_job_id(self, url: str) -> str:
        parsed = urlparse(url)
        if "jk=" in url:
            qs = parse_qs(parsed.query)
            if "jk" in qs:
                return f"indeed_{qs['jk'][0]}"
        path_parts = parsed.path.strip("/").split("/")
        if "job" in path_parts:
            idx = path_parts.index("job")
            if idx + 1 < len(path_parts):
                return f"indeed_{path_parts[idx + 1]}"
        if "viewjob" in path_parts:
            idx = path_parts.index("viewjob")
            if idx + 1 < len(path_parts):
                return f"indeed_{path_parts[idx + 1]}"
        return stable_job_id("indeed", url)

    def parse_job_detail(self, html: str, url: str) -> Optional[ScrapedJob]:
        tree = HTMLParser(html)

        title_el = tree.css_first("h1.jobsearch-JobInfoHeader-title span, h1[data-testid='job-title']")
        title = self.clean_text(title_el.text()) if title_el else ""

        company_el = tree.css_first("[data-testid='inlineHeader-companyName'], .jobsearch-CompanyInfoContainer a")
        company = self.clean_text(company_el.text()) if company_el else ""

        location_el = tree.css_first("[data-testid='inlineHeader-companyLocation'], .jobsearch-JobInfoHeader-location")
        location = self.clean_text(location_el.text()) if location_el else ""

        description_el = tree.css_first("#jobDescriptionText, .jobsearch-jobDescriptionText")
        description = self.clean_text(description_el.text()) if description_el else ""

        salary_el = tree.css_first(".jobsearch-JobMetadataHeader-itemWithIcon .salary-snippet")
        salary_text = salary_el.text() if salary_el else ""
        salary_min, salary_max = self.extract_salary(salary_text)

        full_text = f"{title} {company} {location} {description} {salary_text}"
        job_id = self._extract_job_id(url)

        return ScrapedJob(
            board_job_id=job_id,
            title=title,
            company=company,
            location=location,
            description=description,
            apply_url=url,
            skills=self.extract_skills(full_text),
            salary_min=salary_min,
            salary_max=salary_max,
            job_type=self.detect_job_type(full_text),
            is_remote=self.detect_remote(full_text, location),
        )