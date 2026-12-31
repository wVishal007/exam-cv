import logging

from sqlalchemy.exc import SQLAlchemyError

from database.migrations.schema_tables.schema_tables import (
    alter_generated_resumes_add_pdf_data,
    alter_users_add_email_verification_columns,
    create_ai_usage_events_table,
    create_analysis_feedback_items_table,
    create_chat_rag_tables,
    create_analysis_runs_table,
    create_auth_otps_table,
    create_credit_transactions_table,
    create_credit_wallet_user_trigger,
    create_credit_wallets_table,
    create_auth_sessions_table,
    create_candidate_profiles_table,
    create_generated_resumes_table,
    create_job_descriptions_table,
    create_job_search_tables,
    create_llm_models_table,
    create_llm_requests_table,
    create_prompt_versions_table,
    create_resume_analysis_scores_table,
    create_resume_analysis_table,
    create_resume_table,
    create_resume_templates_table,
    create_resume_version_table,
    create_users_table,
    create_workflow_steps_table,
)


logger = logging.getLogger(__name__)


def create_all_tables():
    create_users_table()
    alter_users_add_email_verification_columns()
    create_resume_templates_table()
    create_llm_models_table()
    create_resume_table()
    create_candidate_profiles_table()
    create_job_descriptions_table()
    create_prompt_versions_table()
    create_analysis_runs_table()
    create_workflow_steps_table()
    create_llm_requests_table()
    create_generated_resumes_table()
    alter_generated_resumes_add_pdf_data()
    create_resume_analysis_table()
    create_resume_analysis_scores_table()
    create_analysis_feedback_items_table()
    create_resume_version_table()
    create_auth_sessions_table()
    create_auth_otps_table()
    create_credit_wallets_table()
    create_credit_transactions_table()
    create_ai_usage_events_table()
    create_credit_wallet_user_trigger()
    create_job_search_tables()
    try:
        create_chat_rag_tables()
    except SQLAlchemyError:
        # Chat/RAG needs the pgvector extension. Keep the core resume app
        # bootable when the extension is unavailable; chat routes then fail
        # explicitly with a missing-table error until it is installed.
        logger.warning(
            "Chat/RAG tables were not created; install the PostgreSQL pgvector extension "
            "and run create_chat_rag_tables() to enable the career coach.",
            exc_info=True,
        )

create_all_tables()