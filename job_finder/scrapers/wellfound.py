import re
from typing import List, Optional
from urllib.parse import urlencode, urljoin, urlparse, parse_qs

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from job_finder.scrapers.base import BaseScraper, ScrapedJob, stable_job_id
from job_finder.models.job_search import JobBoard


class WellfoundScraper(BaseScraper):
    board = JobBoard.WELLFOUND
    base_url = "https://wellfound.com"

    def get_seed_urls(self, keywords: str, location: str = "", remote: bool = False) -> List[str]:
        params = {
            "search": keywords,
            "location": location if location else "",
            "remote": "true" if remote else "false",
            "sort": "newest",
        }
        urls = []
        for page in [1, 2]:
            p = params.copy()
            p["page"] = str(page)
            urls.append(f"{self.base_url}/jobs?{urlencode(p)}")
        return urls

    def parse_job_cards(self, html: str, base_url: str) -> List[ScrapedJob]:
        tree = HTMLParser(html)
        cards = tree.css(".styles_component__JobsListItem, [data-test='JobListItem'], .job-card")
        jobs = []

        for card in cards:
            try:
                job = self._parse_card(card, base_url)
                if job:
                    jobs.append(job)
            except Exception:
                continue

        if not jobs:
            jobs = self._try_alternative_parse(tree, base_url)

        return jobs

    def _try_alternative_parse(self, tree: HTMLParser, base_url: str) -> List[ScrapedJob]:
        jobs = []
        job_links = tree.css("a[href*='/jobs/'], a[href*='/job/']")
        for link in job_links[:20]:
            try:
                href = link.attributes.get("href", "")
                if not href:
                    continue
                apply_url = urljoin(base_url, href)
                title = self.clean_text(link.text())
                if not title or len(title) < 5:
                    continue

                parent = link.parent
                company = ""
                location = ""
                if parent:
                    company_el = parent.css_first("[data-test='CompanyName'], .company-name")
                    company = self.clean_text(company_el.text()) if company_el else ""
                    location_el = parent.css_first("[data-test='JobLocation'], .job-location")
                    location = self.clean_text(location_el.text()) if location_el else ""

                job_id = stable_job_id("wellfound", href)
                full_text = f"{title} {company} {location}"

                jobs.append(ScrapedJob(
                    board_job_id=job_id,
                    title=title[:255],
                    company=company[:255] or "Unknown",
                    location=location[:255],
                    description="",
                    apply_url=apply_url,
                    skills=self.extract_skills(full_text),
                    job_type=self.detect_job_type(full_text),
                    is_remote=self.detect_remote(full_text, location),
                ))
            except Exception:
                continue
        return jobs

    def _parse_card(self, card, base_url: str) -> Optional[ScrapedJob]:
        title_el = card.css_first("[data-test='JobTitle'], .job-title, h2.title")
        if not title_el:
            return None
        title = self.clean_text(title_el.text())

        company_el = card.css_first("[data-test='CompanyName'], .company-name, .startup-name")
        company = self.clean_text(company_el.text()) if company_el else "Unknown"

        location_el = card.css_first("[data-test='JobLocation'], .job-location, .location")
        location = self.clean_text(location_el.text()) if location_el else ""

        link_el = card.css_first("[data-test='JobTitle'] a, .job-title a")
        apply_url = ""
        job_id = ""
        if link_el and link_el.attributes.get("href"):
            href = link_el.attributes["href"]
            apply_url = urljoin(base_url, href)
            job_id = self._extract_job_id(href)

        salary_el = card.css_first("[data-test='Salary'], .salary, .compensation")
        salary_text = salary_el.text() if salary_el else ""
        salary_min, salary_max = self.extract_salary(salary_text)

        summary_el = card.css_first("[data-test='JobDescription'], .job-description, .description")
        summary_text = summary_el.text() if summary_el else ""

        full_text = f"{title} {company} {location} {summary_text} {salary_text}"

        if not job_id:
            job_id = stable_job_id("wellfound", title, company, location)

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
        match = re.search(r"/jobs?/(\d+)", url)
        if match:
            return f"wellfound_{match.group(1)}"
        parsed = urlparse(url)
        if "jobId=" in url:
            qs = parse_qs(parsed.query)
            if "jobId" in qs:
                return f"wellfound_{qs['jobId'][0]}"
        return stable_job_id("wellfound", url)

    def parse_job_detail(self, html: str, url: str) -> Optional[ScrapedJob]:
        tree = HTMLParser(html)

        title_el = tree.css_first("h1[data-test='JobTitle'], h1.job-title")
        title = self.clean_text(title_el.text()) if title_el else ""

        company_el = tree.css_first("[data-test='CompanyName'], .company-name")
        company = self.clean_text(company_el.text()) if company_el else ""

        location_el = tree.css_first("[data-test='JobLocation'], .job-location")
        location = self.clean_text(location_el.text()) if location_el else ""

        description_el = tree.css_first("[data-test='JobDescription'], .job-description, .description")
        description = self.clean_text(description_el.text()) if description_el else ""

        salary_el = tree.css_first("[data-test='Salary'], .salary")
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