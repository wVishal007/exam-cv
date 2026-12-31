import re
from typing import List, Optional
from urllib.parse import urlencode, urljoin, urlparse, parse_qs

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from job_finder.scrapers.base import BaseScraper, ScrapedJob, stable_job_id
from job_finder.models.job_search import JobBoard


class GlassdoorScraper(BaseScraper):
    board = JobBoard.GLASSDOOR
    base_url = "https://www.glassdoor.com"

    def get_seed_urls(self, keywords: str, location: str = "", remote: bool = False) -> List[str]:
        params = {
            "sc.keyword": keywords,
            "locT": "C" if location else "",
            "locId": "",
            "jobType": "",
            "fromAge": "7",
            "sortBy": "date_desc",
        }
        if location:
            params["locT"] = "C"
            params["locId"] = "1147401"

        if remote:
            params["remoteWorkType"] = "1"

        urls = []
        for page in [1, 2, 3]:
            p = params.copy()
            p["p"] = str(page)
            urls.append(f"{self.base_url}/Job/jobs.htm?{urlencode(p)}")
        return urls

    def parse_job_cards(self, html: str, base_url: str) -> List[ScrapedJob]:
        tree = HTMLParser(html)
        cards = tree.css(".JobCard, [data-test='job-card'], .react-job-listing")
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
        title_el = card.css_first("[data-test='job-title'], .JobCard-title, .jobTitle")
        if not title_el:
            return None
        title = self.clean_text(title_el.text())

        company_el = card.css_first("[data-test='employer-name'], .JobCard-employerName, .employerName")
        company = self.clean_text(company_el.text()) if company_el else "Unknown"

        location_el = card.css_first("[data-test='job-location'], .JobCard-location, .jobLocation")
        location = self.clean_text(location_el.text()) if location_el else ""

        link_el = card.css_first("[data-test='job-title'] a, .JobCard-title a")
        apply_url = ""
        job_id = ""
        if link_el and link_el.attributes.get("href"):
            href = link_el.attributes["href"]
            apply_url = urljoin(base_url, href)
            job_id = self._extract_job_id(href)

        salary_el = card.css_first("[data-test='job-salary'], .salaryEstimate")
        salary_text = salary_el.text() if salary_el else ""
        salary_min, salary_max = self.extract_salary(salary_text)

        summary_el = card.css_first("[data-test='job-description'], .jobDescriptionContent")
        summary_text = summary_el.text() if summary_el else ""

        full_text = f"{title} {company} {location} {summary_text} {salary_text}"

        if not job_id:
            job_id = stable_job_id("glassdoor", title, company, location)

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
        if "jobId=" in url:
            qs = parse_qs(parsed.query)
            if "jobId" in qs:
                return f"glassdoor_{qs['jobId'][0]}"
        match = re.search(r"jobId[/=](\d+)", url)
        if match:
            return f"glassdoor_{match.group(1)}"
        return stable_job_id("glassdoor", url)

    def parse_job_detail(self, html: str, url: str) -> Optional[ScrapedJob]:
        tree = HTMLParser(html)

        title_el = tree.css_first("h1[data-test='job-title'], .jobTitle")
        title = self.clean_text(title_el.text()) if title_el else ""

        company_el = tree.css_first("[data-test='employer-name'], .employerName")
        company = self.clean_text(company_el.text()) if company_el else ""

        location_el = tree.css_first("[data-test='job-location'], .jobLocation")
        location = self.clean_text(location_el.text()) if location_el else ""

        description_el = tree.css_first("[data-test='job-description'], .jobDescriptionContent, #JobDescriptionContainer")
        description = self.clean_text(description_el.text()) if description_el else ""

        salary_el = tree.css_first("[data-test='job-salary'], .salaryEstimate")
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