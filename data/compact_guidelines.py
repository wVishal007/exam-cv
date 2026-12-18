"""Condensed rules for the fast Analyze and Rewrite paths.

The long guideline document remains available for opt-in Deep Match. The fast
path needs only the rules that change the compact structured result.
"""

COMPACT_ANALYSIS_GUIDELINES = """
Resume review rules for competitive software engineering roles:

1. Score conservatively from evidence in the resume. Do not inflate scores or
   reward generic claims.
2. Check ATS readability: clear headings, parseable sections, consistent dates,
   plain skill names, and no unsupported acronyms.
3. Reward quantified outcomes only when the number, action, and result are
   present. Do not infer metrics.
4. Penalise duty-only bullets, missing role-relevant keywords, unsupported
   claims, and skills listed without project or work evidence.
5. Keep feedback short, specific, and tied to the resume text.
6. If a job description is provided, compare only terms supported by that
   description. Otherwise report that no job matching was performed.
7. Never invent achievements, metrics, technologies, dates, or experience.
"""

COMPACT_REWRITE_GUIDELINES = """
Rewrite rules:

- Preserve every fact. Never add experience, metrics, tools, dates, or claims
  that are not in the original resume.
- Use the analysis feedback to improve clarity, ATS parsing, and evidence-led
  impact. Remove filler and keyword stuffing.
- Strengthen bullets with action + scope + result only where the source text
  supports each part.
- Keep the resume to one page and follow the supplied LaTeX template exactly.
- The preamble, macros, and header are locked. Only the BODY may be rewritten.
"""
