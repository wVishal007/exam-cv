from database.db import engine, text


def create_users_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS users (
            user_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            name TEXT,
            email TEXT UNIQUE,
            password TEXT,
            email_verified BOOLEAN NOT NULL DEFAULT FALSE,
            email_verified_at TIMESTAMPTZ
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)


def create_resume_templates_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS resume_templates (
            template_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            template_key TEXT,
            preview_img TEXT,
            name TEXT,
            version TEXT,
            style_metadata JSONB,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("resume_templates table created")


def create_llm_models_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS llm_models (
            model_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            provider TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (provider, name)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("llm_models table created")


def create_resume_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS resumes (
            resume_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT,
            raw_text TEXT,
            file_name TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("resume table created")


def create_candidate_profiles_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS candidate_profiles (
            profile_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT,
            source_resume_id BIGINT,
            profile_json JSONB,
            profile_version INTEGER,
            content_hash TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (source_resume_id) REFERENCES resumes(resume_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("candidate_profiles table created")


def create_job_descriptions_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS job_descriptions (
            job_description_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT,
            title TEXT,
            company TEXT,
            raw_text TEXT,
            source_url TEXT,
            location TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ,
            is_archived BOOLEAN DEFAULT FALSE,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("job_descriptions table created")


def create_prompt_versions_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS prompt_versions (
            prompt_version_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            prompt_key TEXT NOT NULL,
            version TEXT NOT NULL,
            prompt_text TEXT NOT NULL,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (prompt_key, version)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("prompt_versions table created")


def create_analysis_runs_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS analysis_runs (
            run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT,
            resume_id BIGINT,
            job_description_id BIGINT,
            run_type TEXT,
            status TEXT,
            progress_percent INTEGER,
            requested_template TEXT,
            error_message TEXT,
            started_at TIMESTAMPTZ,
            completed_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (resume_id) REFERENCES resumes(resume_id),
            FOREIGN KEY (job_description_id)
                REFERENCES job_descriptions(job_description_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("analysis_runs table created")


def create_workflow_steps_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS workflow_steps (
            step_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            run_id BIGINT,
            node_name TEXT,
            attempt_number INTEGER,
            status TEXT,
            input_ref JSONB,
            output_ref JSONB,
            error_message TEXT,
            started_at TIMESTAMPTZ,
            completed_at TIMESTAMPTZ,
            FOREIGN KEY (run_id) REFERENCES analysis_runs(run_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("workflow_steps table created")


def create_llm_requests_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS llm_requests (
            request_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            run_id BIGINT,
            step_id BIGINT,
            provider TEXT,
            model_name TEXT,
            prompt_version_id BIGINT,
            input_tokens INTEGER,
            output_tokens INTEGER,
            latency_ms INTEGER,
            estimated_cost NUMERIC(12, 6),
            status TEXT,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (run_id) REFERENCES analysis_runs(run_id),
            FOREIGN KEY (step_id) REFERENCES workflow_steps(step_id),
            FOREIGN KEY (prompt_version_id)
                REFERENCES prompt_versions(prompt_version_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("llm_requests table created")


def create_generated_resumes_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS generated_resumes (
            new_resume_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            resume_id BIGINT,
            template_id BIGINT,
            template_version TEXT,
            latex_code TEXT,
            preview_img_url TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            model_id INTEGER,
            profile_id BIGINT,
            prompt_version_id BIGINT,
            pdf_storage_key TEXT,
            pdf_data BYTEA,
            validation_status TEXT,
            page_count INTEGER,
            factuality_status TEXT,
            FOREIGN KEY (resume_id) REFERENCES resumes(resume_id),
            FOREIGN KEY (template_id) REFERENCES resume_templates(template_id),
            FOREIGN KEY (model_id) REFERENCES llm_models(model_id),
            FOREIGN KEY (profile_id) REFERENCES candidate_profiles(profile_id),
            FOREIGN KEY (prompt_version_id)
                REFERENCES prompt_versions(prompt_version_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("generated_resumes table created")


def alter_generated_resumes_add_pdf_data():
    query = text("""
        ALTER TABLE generated_resumes
        ADD COLUMN IF NOT EXISTS pdf_data BYTEA
    """)
    with engine.begin() as conn:
        conn.execute(query)


def alter_users_add_email_verification_columns():
    queries = [
        text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE
        """),
        text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ
        """),
    ]
    with engine.begin() as conn:
        for query in queries:
            conn.execute(query)


def create_auth_otps_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS auth_otps (
            otp_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
            email TEXT NOT NULL,
            purpose TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            consumed_at TIMESTAMPTZ,
            attempt_count INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            last_sent_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    indexes = [
        text("""
            CREATE INDEX IF NOT EXISTS idx_auth_otps_email_purpose_created_at
            ON auth_otps (email, purpose, created_at DESC)
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_auth_otps_active_lookup
            ON auth_otps (email, purpose, expires_at)
        """),
    ]
    with engine.begin() as conn:
        conn.execute(query)
        for index in indexes:
            conn.execute(index)


def create_resume_analysis_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS resume_analysis (
            analysis_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            resume_id BIGINT,
            ats_score INTEGER,
            feedback TEXT,
            model_id INTEGER,
            suggestions TEXT,
            analysis_match_score INTEGER,
            job_vs_resume_analysis TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            run_id BIGINT,
            FOREIGN KEY (resume_id) REFERENCES resumes(resume_id),
            FOREIGN KEY (model_id) REFERENCES llm_models(model_id),
            FOREIGN KEY (run_id) REFERENCES analysis_runs(run_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("resume_analysis table created")


def create_resume_analysis_scores_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS resume_analysis_scores (
            score_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            analysis_id BIGINT,
            dimension TEXT,
            score INTEGER,
            weight NUMERIC(5, 2),
            feedback TEXT,
            FOREIGN KEY (analysis_id)
                REFERENCES resume_analysis(analysis_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("resume_analysis_scores table created")


def create_analysis_feedback_items_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS analysis_feedback_items (
            feedback_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            analysis_id BIGINT,
            priority TEXT,
            category TEXT,
            problem TEXT,
            why_it_matters TEXT,
            recommended_fix TEXT,
            status TEXT,
            sort_order INTEGER,
            FOREIGN KEY (analysis_id)
                REFERENCES resume_analysis(analysis_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("analysis_feedback_items table created")


def create_resume_version_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS resume_version (
            version_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            resume_id BIGINT,
            new_resume_id BIGINT,
            ats_score INTEGER,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (resume_id) REFERENCES resumes(resume_id),
            FOREIGN KEY (new_resume_id)
                REFERENCES generated_resumes(new_resume_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)
    print("resume_version table created")


def create_auth_sessions_table():
    query = text("""
        CREATE TABLE IF NOT EXISTS auth_sessions (
            session_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT,
            token_hash TEXT NOT NULL,
            device_name TEXT,
            ip_address INET,
            user_agent TEXT,
            expires_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_used_at TIMESTAMPTZ,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)
    with engine.begin() as conn:
        conn.execute(query)


def create_credit_wallets_table():
    """One cached wallet per user. The ledger, not this cache, is authoritative."""
    query = text("""
        CREATE TABLE IF NOT EXISTS credit_wallets (
            user_id BIGINT PRIMARY KEY
                REFERENCES users(user_id) ON DELETE CASCADE,
            entitlement TEXT NOT NULL DEFAULT 'unlimited'
                CHECK (entitlement IN ('unlimited', 'metered')),
            available_credits INTEGER NOT NULL DEFAULT 0
                CHECK (available_credits >= 0),
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    backfill = text("""
        INSERT INTO credit_wallets (user_id, entitlement, available_credits)
        SELECT user_id, 'unlimited', 0 FROM users
        ON CONFLICT (user_id) DO NOTHING
    """)
    with engine.begin() as conn:
        conn.execute(query)
        conn.execute(backfill)
    print("credit_wallets table created")


def create_credit_transactions_table():
    """Append-only credit ledger. Never UPDATE or DELETE a row."""
    table = text("""
        CREATE TABLE IF NOT EXISTS credit_transactions (
            transaction_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT NOT NULL
                REFERENCES credit_wallets(user_id) ON DELETE CASCADE,
            operation TEXT NOT NULL,
            amount INTEGER NOT NULL,
            balance_after INTEGER,
            entitlement TEXT NOT NULL,
            reference_type TEXT,
            reference_id BIGINT,
            description TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    indexes = [
        text("""
            CREATE INDEX IF NOT EXISTS idx_credit_transactions_user_created_at
            ON credit_transactions (user_id, created_at DESC)
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_credit_transactions_reference
            ON credit_transactions (reference_type, reference_id)
        """),
    ]
    guard = text("""
        CREATE OR REPLACE FUNCTION reject_credit_transaction_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'credit_transactions is append-only';
        END;
        $$ LANGUAGE plpgsql
    """)
    drop_trigger = text("""
        DROP TRIGGER IF EXISTS credit_transactions_append_only
        ON credit_transactions
    """)
    create_trigger = text("""
        CREATE TRIGGER credit_transactions_append_only
        BEFORE UPDATE OR DELETE ON credit_transactions
        FOR EACH ROW EXECUTE FUNCTION reject_credit_transaction_mutation()
    """)
    with engine.begin() as conn:
        conn.execute(table)
        for index in indexes:
            conn.execute(index)
        conn.execute(guard)
        conn.execute(drop_trigger)
        conn.execute(create_trigger)
    print("credit_transactions table created")


def create_ai_usage_events_table():
    """Actual model usage and internal estimated cost for every AI operation."""
    table = text("""
        CREATE TABLE IF NOT EXISTS ai_usage_events (
            usage_event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            operation TEXT NOT NULL,
            model_id INTEGER REFERENCES llm_models(model_id),
            model_name TEXT,
            credit_transaction_id BIGINT
                REFERENCES credit_transactions(transaction_id),
            credit_amount INTEGER NOT NULL DEFAULT 0,
            input_tokens INTEGER,
            output_tokens INTEGER,
            total_tokens INTEGER,
            latency_ms INTEGER,
            api_attempts INTEGER NOT NULL DEFAULT 1,
            api_failures INTEGER NOT NULL DEFAULT 0,
            retry_count INTEGER NOT NULL DEFAULT 0,
            estimated_cost NUMERIC(12, 6),
            truncated BOOLEAN NOT NULL DEFAULT FALSE,
            status TEXT NOT NULL DEFAULT 'success',
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    indexes = [
        text("""
            CREATE INDEX IF NOT EXISTS idx_ai_usage_events_user_created_at
            ON ai_usage_events (user_id, created_at DESC)
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_ai_usage_events_operation_created_at
            ON ai_usage_events (operation, created_at DESC)
        """),
    ]
    with engine.begin() as conn:
        conn.execute(table)
        for index in indexes:
            conn.execute(index)
    print("ai_usage_events table created")


def create_credit_wallet_user_trigger():
    """New users inherit the configured default entitlement automatically."""
    guard = text("""
        CREATE OR REPLACE FUNCTION ensure_user_credit_wallet()
        RETURNS trigger AS $$
        BEGIN
            INSERT INTO credit_wallets (user_id, entitlement, available_credits)
            VALUES (NEW.user_id, 'unlimited', 0)
            ON CONFLICT (user_id) DO NOTHING;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """)
    drop_trigger = text("DROP TRIGGER IF EXISTS users_credit_wallet ON users")
    create_trigger = text("""
        CREATE TRIGGER users_credit_wallet
        AFTER INSERT ON users
        FOR EACH ROW EXECUTE FUNCTION ensure_user_credit_wallet()
    """)
    with engine.begin() as conn:
        conn.execute(guard)
        conn.execute(drop_trigger)
        conn.execute(create_trigger)


def create_chat_rag_tables():
    """Career coach sessions and pgvector knowledge-base index.

    Mirrors database/migrations/chat_rag.sql so create_all_tables() sets up the
    complete schema; pgvector must be available to the database role.
    """
    statements = [
        text("CREATE EXTENSION IF NOT EXISTS vector"),
        text("""
            CREATE TABLE IF NOT EXISTS kb_documents (
                document_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                source       TEXT NOT NULL UNIQUE,
                title        TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                updated_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """),
        text("""
            CREATE TABLE IF NOT EXISTS kb_chunks (
                chunk_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                document_id BIGINT NOT NULL REFERENCES kb_documents(document_id) ON DELETE CASCADE,
                chunk_index INTEGER NOT NULL,
                content     TEXT NOT NULL,
                embedding   vector(768) NOT NULL,
                UNIQUE (document_id, chunk_index)
            )
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_kb_chunks_embedding
            ON kb_chunks USING hnsw (embedding vector_cosine_ops)
        """),
        text("""
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                user_id    BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                title      TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_chat_sessions_user
            ON chat_sessions (user_id, updated_at DESC)
        """),
        text("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                message_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                session_id BIGINT NOT NULL REFERENCES chat_sessions(session_id) ON DELETE CASCADE,
                role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content    TEXT NOT NULL,
                verdict    TEXT NOT NULL DEFAULT 'ok',
                sources    JSONB NOT NULL DEFAULT '[]'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_chat_messages_session
            ON chat_messages (session_id, message_id)
        """),
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(statement)
    print("chat and rag tables created")


def create_job_search_tables():
    """Job search feature - saved searches and scraped listings."""
    statements = [
        text("""
            DO $$ BEGIN
                CREATE TYPE job_board AS ENUM ('indeed', 'glassdoor', 'wellfound');
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
        """),
        text("""
            DO $$ BEGIN
                CREATE TYPE job_type AS ENUM ('full-time', 'contract', 'internship');
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
        """),
        text("""
            DO $$ BEGIN
                CREATE TYPE search_frequency AS ENUM ('6h', '24h');
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$;
        """),
        text("""
            CREATE TABLE IF NOT EXISTS job_searches (
                search_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                keywords TEXT NOT NULL,
                location TEXT DEFAULT '',
                remote BOOLEAN NOT NULL DEFAULT FALSE,
                job_type job_type NOT NULL DEFAULT 'full-time',
                frequency search_frequency NOT NULL DEFAULT '6h',
                last_run_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_job_searches_user
            ON job_searches (user_id, created_at DESC)
        """),
        text("""
            CREATE TABLE IF NOT EXISTS job_listings (
                listing_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                search_id BIGINT REFERENCES job_searches(search_id) ON DELETE SET NULL,
                board job_board NOT NULL,
                board_job_id TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                location TEXT DEFAULT '',
                description JSONB DEFAULT '""'::jsonb,
                apply_url TEXT DEFAULT '',
                skills JSONB DEFAULT '[]'::jsonb,
                salary_min INTEGER,
                salary_max INTEGER,
                job_type TEXT DEFAULT '',
                is_remote BOOLEAN NOT NULL DEFAULT FALSE,
                scrape_status TEXT NOT NULL DEFAULT 'success',
                last_scraped_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """),
        text("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_job_listings_board_job_id
            ON job_listings (board, board_job_id)
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_job_listings_skills
            ON job_listings USING gin (skills)
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_job_listings_location
            ON job_listings (location)
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_job_listings_search
            ON job_listings (search_id)
        """),
        text("""
            CREATE INDEX IF NOT EXISTS idx_job_listings_created_at
            ON job_listings (created_at DESC)
        """),
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(statement)
    print("job search tables created")
