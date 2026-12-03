-- Durable WebSocket chat sessions and ordered transcript for Part 2.
CREATE TABLE IF NOT EXISTS public.chat_sessions (
    session_id uuid PRIMARY KEY,
    agent_id varchar(64) NOT NULL CHECK (agent_id = 'first_line_support'),
    user_id bigint NOT NULL,
    client_id varchar(128),
    status varchar(16) NOT NULL CHECK (status IN ('active', 'interrupted', 'closed')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_chat_sessions_user_created
    ON public.chat_sessions (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.chat_messages (
    message_id uuid PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES public.chat_sessions(session_id) ON DELETE CASCADE,
    sequence bigint NOT NULL,
    role varchar(16) NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL DEFAULT '',
    status varchar(16) NOT NULL CHECK (status IN ('streaming', 'completed', 'interrupted', 'failed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (session_id, sequence)
);
CREATE INDEX IF NOT EXISTS ix_chat_messages_session_sequence
    ON public.chat_messages (session_id, sequence);

ALTER TABLE public.chat_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.chat_sessions, public.chat_messages FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON TABLE public.chat_sessions, public.chat_messages TO service_role;
