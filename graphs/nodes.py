from agents.analyzer_agent import get_analyzer_model
from agents.deep_match_agent import get_deep_match_model
from agents.resume_rewrite_agent import get_rewrite_model
from config.settings import settings
from llms.usage_tracking import UsageTrackingCallback, usage_dicts
from utils.mapping import template_map, assemble_map, format_rules_map
from utils.candidate_info import extract_candidate_info

from .agent_states import agentState

NO_JD_MARKER = "no job description provided so analyze resume and tailor it as job market"


class TruncatedOutputError(ValueError):
    """The model hit its output limit before producing a valid structured result."""


def has_job_description(job_description: str | None) -> bool:
    value = (job_description or "").strip().lower()
    return bool(value) and value != NO_JD_MARKER


def _invoke_with_usage(model, prompt: str, model_name: str, state: agentState):
    callback = UsageTrackingCallback(model_name=model_name)
    response = model.invoke(prompt, config={"callbacks": [callback]})
    usage = usage_dicts(callback)
    state["ai_usage"] = list(state.get("ai_usage") or []) + usage

    if any(item["truncated"] for item in usage):
        raise TruncatedOutputError(
            "The model response was truncated before completion. Please try again."
        )
    return response, usage


def _compact_jd_instruction(job_description: str, has_jd: bool) -> str:
    if has_jd:
        return (
            "JOB DESCRIPTION:\n"
            f"{job_description}\n\n"
            "Compare the resume with this description. Keep job_vs_resume_analysis "
            "brief. Use 0 only when there is no meaningful match."
        )
    return (
        "NO JOB DESCRIPTION PROVIDED:\n"
        "- Set analysis_match_score to 0\n"
        "- State in job_vs_resume_analysis that no job matching was performed\n"
        "- Do not infer role requirements"
    )


def _deep_jd_instruction(job_description: str) -> str:
    return (
        "JOB DESCRIPTION FOR DEEP MATCH:\n"
        f"{job_description}\n\n"
        "Extract required and preferred skills, tools, and responsibilities. "
        "Classify each term as matching, weakly demonstrated, missing, or "
        "do-not-add-without-evidence. Every classification must cite evidence "
        "from the resume or state that none exists."
    )


class ResumeAgent:
    def analyze_resume(self, data, guidelines, job_description):
        has_jd = has_job_description(job_description)
        prompt = (
            "You are an expert technical recruiter and ATS reviewer.\n\n"
            "Analyze the resume objectively for competitive engineering roles. "
            "Be conservative and evidence-led. Never invent facts.\n\n"
            f"RULES:\n{guidelines}\n\n"
            f"RESUME:\n{data}\n\n"
            f"{_compact_jd_instruction(job_description, has_jd)}\n\n"
            "Return the compact structured analysis."
        )
        return get_analyzer_model(), prompt

    def deep_match(self, data, guidelines, job_description):
        prompt = (
            "You are a senior technical recruiter performing a detailed, "
            "evidence-based job match review.\n\n"
            f"FULL REVIEW GUIDELINES:\n{guidelines}\n\n"
            f"RESUME:\n{data}\n\n"
            f"{_deep_jd_instruction(job_description)}\n\n"
            "Return the detailed structured match analysis."
        )
        return get_deep_match_model(), prompt

    def rewrite_resume(self, data, feedback, format, format_rules, guidelines):
        prompt = (
            "You are a professional resume writer. Rewrite only the BODY of the "
            "resume using the analysis feedback.\n\n"
            f"RULES:\n{guidelines}\n\n"
            f"ORIGINAL RESUME:\n{data}\n\n"
            f"ANALYSIS FEEDBACK:\n{feedback}\n\n"
            f"REQUIRED LATEX TEMPLATE:\n{format}\n\n"
            f"LATEX FORMAT RULES:\n{format_rules}\n\n"
            "Return the rewritten LaTeX source and a short change summary."
        )
        return get_rewrite_model(), prompt


agent = ResumeAgent()


def _analysis_values(response) -> dict:
    return {
        "ats_score": response.ats_score,
        "feedback": response.feedback,
        "suggestions": response.suggestions,
        "job_vs_resume_analysis": response.job_vs_resume_analysis,
        "analysis_match_score": response.analysis_match_score,
    }


def analyze(state: agentState):
    reused = state.get("reused_analysis")
    if reused:
        return {
            **reused,
            "ai_usage": [],
            "analysis_reused": True,
        }

    model, prompt = agent.analyze_resume(
        state["data"],
        state["guidelines"],
        state["job_description"],
    )
    response, usage = _invoke_with_usage(
        model,
        prompt,
        settings.ANALYZER_MODEL,
        state,
    )
    return {
        **_analysis_values(response),
        "ai_usage": usage,
        "analysis_reused": False,
    }


def deep_match(state: agentState):
    model, prompt = agent.deep_match(
        state["data"],
        state["guidelines"],
        state["job_description"],
    )
    response, usage = _invoke_with_usage(
        model,
        prompt,
        settings.DEEP_MATCH_MODEL,
        state,
    )
    return {
        "ai_usage": usage,
        "deep_match": response.model_dump(),
    }


def rewrite(state: agentState):
    selected_format = state["resume_format"]
    if selected_format not in template_map:
        raise ValueError(f"Unknown resume template: {selected_format}")

    model, prompt = agent.rewrite_resume(
        data=state["data"],
        feedback=state["feedback"],
        format=template_map[selected_format],
        format_rules=format_rules_map[selected_format],
        guidelines=state["guidelines"],
    )
    response, usage = _invoke_with_usage(
        model,
        prompt,
        settings.REWRITE_MODEL,
        state,
    )
    info = extract_candidate_info(state["data"])
    final_latex = assemble_map[selected_format](response.latex_code, info=info)
    analysis_usage = list(state.get("ai_usage") or [])

    return {
        "ats_score": max(state["ats_score"], response.ats_score),
        "latex_code": final_latex,
        "rewrite_changes_summary": response.changes_summary,
        "rewrite_improvements_made": response.improvements_made,
        "ai_usage": analysis_usage + usage,
    }


def conditional_node(state: agentState):
    if state["scope"] == 1:
        return "end"
    return "rewrite"
