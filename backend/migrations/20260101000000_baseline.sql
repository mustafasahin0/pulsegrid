-- PulseGrid sqlx baseline (Phase 9a).
--
-- Squashed from the Alembic chain at head 0081 (last-python-state tag,
-- origin/main d9d9f702): `alembic upgrade head` on a throwaway
-- PostgreSQL 16, then `pg_dump --schema-only --no-owner --no-privileges
-- --exclude-table=alembic_version`. The two pg_dump psql meta-commands
-- (\restrict / \unrestrict) and the empty-search_path set_config line
-- were stripped: sqlx runs plain SQL, and an empty search_path breaks
-- sqlx bookkeeping inserts into _sqlx_migrations.
--
-- Alembic is frozen at 0081; this file is the only schema source going
-- forward. Rust never runs DDL at startup: apply with
-- `pulsegrid-rust migrate` (sqlx) BEFORE containers start, mirroring the
-- old `alembic upgrade head` step. To change the schema, add a new
-- sqlx migration file with a later timestamp -- never edit this baseline.

--
-- PostgreSQL database dump
--


-- Dumped from database version 16.16
-- Dumped by pg_dump version 16.16

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: action_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.action_items (
    id integer NOT NULL,
    org_id integer NOT NULL,
    incident_id integer,
    postmortem_id integer,
    title character varying(255) NOT NULL,
    description text,
    owner_user_id integer,
    priority character varying(20) DEFAULT 'medium'::character varying NOT NULL,
    status character varying(20) DEFAULT 'open'::character varying NOT NULL,
    due_date date,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at timestamp with time zone
);


--
-- Name: action_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.action_items_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: action_items_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.action_items_id_seq OWNED BY public.action_items.id;


--
-- Name: agent_investigation_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_investigation_steps (
    id integer NOT NULL,
    investigation_id integer NOT NULL,
    org_id integer NOT NULL,
    step_order integer NOT NULL,
    tool_name character varying(64) NOT NULL,
    status character varying(32) DEFAULT 'completed'::character varying NOT NULL,
    summary text DEFAULT ''::text NOT NULL,
    evidence_json text DEFAULT '{}'::text NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: agent_investigation_steps_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.agent_investigation_steps_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agent_investigation_steps_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.agent_investigation_steps_id_seq OWNED BY public.agent_investigation_steps.id;


--
-- Name: agent_investigations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_investigations (
    id integer NOT NULL,
    org_id integer NOT NULL,
    incident_id integer NOT NULL,
    triggered_by_user_id integer,
    status character varying(32) DEFAULT 'completed'::character varying NOT NULL,
    provider character varying(32) DEFAULT 'deterministic'::character varying NOT NULL,
    model_name character varying(128),
    fallback_reason character varying(255),
    summary text DEFAULT ''::text NOT NULL,
    root_cause_hypothesis text DEFAULT ''::text NOT NULL,
    confidence_score integer DEFAULT 0 NOT NULL,
    started_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: agent_investigations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.agent_investigations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agent_investigations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.agent_investigations_id_seq OWNED BY public.agent_investigations.id;


--
-- Name: agent_proposed_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_proposed_actions (
    id integer NOT NULL,
    investigation_id integer NOT NULL,
    org_id integer NOT NULL,
    action_type character varying(64) NOT NULL,
    title character varying(255) NOT NULL,
    rationale text DEFAULT ''::text NOT NULL,
    payload_json text DEFAULT '{}'::text NOT NULL,
    status character varying(32) DEFAULT 'pending'::character varying NOT NULL,
    decided_by_user_id integer,
    decided_at timestamp with time zone,
    execution_result text,
    executed_resource_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: agent_proposed_actions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.agent_proposed_actions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agent_proposed_actions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.agent_proposed_actions_id_seq OWNED BY public.agent_proposed_actions.id;


--
-- Name: alert_channels; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_channels (
    id integer NOT NULL,
    org_id integer NOT NULL,
    type character varying(10) NOT NULL,
    config_json text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    active_hours_json text,
    secrets_json text
);


--
-- Name: alert_channels_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.alert_channels_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: alert_channels_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.alert_channels_id_seq OWNED BY public.alert_channels.id;


--
-- Name: alert_silences; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_silences (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    monitor_id integer,
    match_severity character varying(20),
    reason text,
    starts_at timestamp with time zone NOT NULL,
    ends_at timestamp with time zone NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    suppressed_count integer DEFAULT 0 NOT NULL,
    created_by_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: alert_silences_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.alert_silences_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: alert_silences_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.alert_silences_id_seq OWNED BY public.alert_silences.id;


--
-- Name: anomaly_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.anomaly_events (
    id integer NOT NULL,
    org_id integer NOT NULL,
    rule_id integer NOT NULL,
    monitor_id integer NOT NULL,
    observed_value double precision NOT NULL,
    baseline_mean double precision NOT NULL,
    baseline_stddev double precision NOT NULL,
    z_score double precision NOT NULL,
    status character varying(20) DEFAULT 'open'::character varying NOT NULL,
    detected_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: anomaly_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.anomaly_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: anomaly_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.anomaly_events_id_seq OWNED BY public.anomaly_events.id;


--
-- Name: anomaly_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.anomaly_rules (
    id integer NOT NULL,
    org_id integer NOT NULL,
    monitor_id integer NOT NULL,
    metric character varying(30) DEFAULT 'latency_ms'::character varying NOT NULL,
    z_score_threshold double precision DEFAULT '3'::double precision NOT NULL,
    baseline_window_hours integer DEFAULT 24 NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: anomaly_rules_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.anomaly_rules_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: anomaly_rules_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.anomaly_rules_id_seq OWNED BY public.anomaly_rules.id;


--
-- Name: api_keys; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.api_keys (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    key_prefix character varying(32) NOT NULL,
    hashed_key character varying(64) NOT NULL,
    last_used_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    scopes_json text DEFAULT '["read"]'::text NOT NULL
);


--
-- Name: api_keys_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.api_keys_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: api_keys_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.api_keys_id_seq OWNED BY public.api_keys.id;


--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_logs (
    id integer NOT NULL,
    org_id integer NOT NULL,
    actor_user_id integer,
    action character varying(64) NOT NULL,
    resource_type character varying(32) NOT NULL,
    resource_id character varying(64),
    metadata_json text,
    ip_address character varying(64),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: audit_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: audit_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_logs_id_seq OWNED BY public.audit_logs.id;


--
-- Name: browser_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.browser_runs (
    id integer NOT NULL,
    monitor_id integer NOT NULL,
    org_id integer NOT NULL,
    status character varying(10) NOT NULL,
    total_duration_ms integer DEFAULT 0 NOT NULL,
    step_results_json text DEFAULT '[]'::text NOT NULL,
    error_message text,
    screenshot_png bytea,
    ran_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: browser_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.browser_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: browser_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.browser_runs_id_seq OWNED BY public.browser_runs.id;


--
-- Name: chaos_drills; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.chaos_drills (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    service_id integer,
    drill_type character varying(20) DEFAULT 'failover'::character varying NOT NULL,
    hypothesis text,
    status character varying(20) DEFAULT 'planned'::character varying NOT NULL,
    started_at timestamp with time zone,
    ended_at timestamp with time zone,
    outcome_notes text,
    passed boolean,
    created_by_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: chaos_drills_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.chaos_drills_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: chaos_drills_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.chaos_drills_id_seq OWNED BY public.chaos_drills.id;


--
-- Name: check_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.check_results (
    id integer NOT NULL,
    monitor_id integer NOT NULL,
    status character varying(10) NOT NULL,
    latency_ms integer,
    status_code integer,
    error_message text,
    checked_at timestamp with time zone DEFAULT now() NOT NULL,
    ssl_expiry_days integer,
    assertion_error character varying(500),
    region character varying(20) DEFAULT 'us-east'::character varying NOT NULL,
    probe_agent_id integer
);


--
-- Name: check_results_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.check_results_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: check_results_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.check_results_id_seq OWNED BY public.check_results.id;


--
-- Name: config_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_snapshots (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    format character varying(20) DEFAULT 'json'::character varying NOT NULL,
    payload_json text NOT NULL,
    monitors_count integer DEFAULT 0 NOT NULL,
    slos_count integer DEFAULT 0 NOT NULL,
    created_by_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: config_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.config_snapshots_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: config_snapshots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.config_snapshots_id_seq OWNED BY public.config_snapshots.id;


--
-- Name: custom_dashboards; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.custom_dashboards (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    description text,
    widgets_json text DEFAULT '[]'::text NOT NULL,
    is_public boolean DEFAULT false NOT NULL,
    share_token character varying(64) NOT NULL,
    created_by_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: custom_dashboards_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.custom_dashboards_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: custom_dashboards_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.custom_dashboards_id_seq OWNED BY public.custom_dashboards.id;


--
-- Name: deployments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.deployments (
    id integer NOT NULL,
    org_id integer NOT NULL,
    service_id integer,
    environment character varying(50) DEFAULT 'production'::character varying NOT NULL,
    version character varying(120) NOT NULL,
    commit_sha character varying(64),
    summary text,
    deployed_by character varying(255),
    status character varying(20) DEFAULT 'succeeded'::character varying NOT NULL,
    deployed_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: deployments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.deployments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: deployments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.deployments_id_seq OWNED BY public.deployments.id;


--
-- Name: escalation_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.escalation_policies (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    description text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: escalation_policies_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.escalation_policies_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: escalation_policies_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.escalation_policies_id_seq OWNED BY public.escalation_policies.id;


--
-- Name: escalation_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.escalation_steps (
    id integer NOT NULL,
    policy_id integer NOT NULL,
    step_order integer NOT NULL,
    delay_minutes integer DEFAULT 0 NOT NULL,
    alert_channel_id integer NOT NULL
);


--
-- Name: escalation_steps_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.escalation_steps_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: escalation_steps_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.escalation_steps_id_seq OWNED BY public.escalation_steps.id;


--
-- Name: external_dependencies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.external_dependencies (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    provider character varying(30) DEFAULT 'custom'::character varying NOT NULL,
    status_url character varying(500),
    current_status character varying(20) DEFAULT 'operational'::character varying NOT NULL,
    last_checked_at timestamp with time zone,
    last_note text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: external_dependencies_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.external_dependencies_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: external_dependencies_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.external_dependencies_id_seq OWNED BY public.external_dependencies.id;


--
-- Name: external_dependency_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.external_dependency_events (
    id integer NOT NULL,
    dependency_id integer NOT NULL,
    previous_status character varying(20) NOT NULL,
    new_status character varying(20) NOT NULL,
    note text,
    recorded_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: external_dependency_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.external_dependency_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: external_dependency_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.external_dependency_events_id_seq OWNED BY public.external_dependency_events.id;


--
-- Name: heartbeats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.heartbeats (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    token character varying(64) NOT NULL,
    expected_interval_seconds integer DEFAULT 3600 NOT NULL,
    grace_seconds integer DEFAULT 60 NOT NULL,
    status character varying(10) DEFAULT 'pending'::character varying NOT NULL,
    last_ping_at timestamp with time zone,
    last_ping_ip character varying(64),
    last_payload text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: heartbeats_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.heartbeats_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: heartbeats_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.heartbeats_id_seq OWNED BY public.heartbeats.id;


--
-- Name: inbound_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inbound_events (
    id integer NOT NULL,
    integration_id integer NOT NULL,
    org_id integer NOT NULL,
    external_id character varying(120),
    title character varying(255) NOT NULL,
    severity character varying(20) NOT NULL,
    payload_json text NOT NULL,
    incident_id integer,
    received_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: inbound_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.inbound_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: inbound_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.inbound_events_id_seq OWNED BY public.inbound_events.id;


--
-- Name: inbound_integrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inbound_integrations (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    source_type character varying(30) DEFAULT 'generic'::character varying NOT NULL,
    ingest_token character varying(64) NOT NULL,
    default_severity character varying(20) DEFAULT 'warning'::character varying NOT NULL,
    auto_create_incident boolean DEFAULT true NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    events_received integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: inbound_integrations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.inbound_integrations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: inbound_integrations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.inbound_integrations_id_seq OWNED BY public.inbound_integrations.id;


--
-- Name: incident_clusters; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_clusters (
    id integer NOT NULL,
    org_id integer NOT NULL,
    fingerprint character varying(64) NOT NULL,
    title character varying(255) NOT NULL,
    occurrence_count integer DEFAULT 1 NOT NULL,
    first_seen timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    last_seen timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: incident_clusters_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_clusters_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_clusters_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_clusters_id_seq OWNED BY public.incident_clusters.id;


--
-- Name: incident_comment_mentions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_comment_mentions (
    id integer NOT NULL,
    comment_id integer NOT NULL,
    org_id integer NOT NULL,
    mentioned_user_id integer NOT NULL
);


--
-- Name: incident_comment_mentions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_comment_mentions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_comment_mentions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_comment_mentions_id_seq OWNED BY public.incident_comment_mentions.id;


--
-- Name: incident_comments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_comments (
    id integer NOT NULL,
    org_id integer NOT NULL,
    incident_id integer NOT NULL,
    author_id integer,
    body text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    edited_at timestamp with time zone,
    deleted_at timestamp with time zone
);


--
-- Name: incident_comments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_comments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_comments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_comments_id_seq OWNED BY public.incident_comments.id;


--
-- Name: incident_roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_roles (
    id integer NOT NULL,
    incident_id integer NOT NULL,
    user_id integer NOT NULL,
    role character varying(20) NOT NULL,
    assigned_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: incident_roles_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_roles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_roles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_roles_id_seq OWNED BY public.incident_roles.id;


--
-- Name: incident_runbook_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_runbook_runs (
    id integer NOT NULL,
    incident_id integer NOT NULL,
    runbook_id integer NOT NULL,
    completed_steps_json text DEFAULT '[]'::text NOT NULL,
    status character varying(20) DEFAULT 'in_progress'::character varying NOT NULL,
    started_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at timestamp with time zone
);


--
-- Name: incident_runbook_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_runbook_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_runbook_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_runbook_runs_id_seq OWNED BY public.incident_runbook_runs.id;


--
-- Name: incident_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_templates (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    slug character varying(120) NOT NULL,
    default_title character varying(255) NOT NULL,
    default_severity character varying(20) DEFAULT 'major'::character varying NOT NULL,
    default_message text,
    is_public boolean DEFAULT true NOT NULL,
    default_runbook_id integer,
    created_by_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: incident_templates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_templates_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_templates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_templates_id_seq OWNED BY public.incident_templates.id;


--
-- Name: incident_updates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_updates (
    id integer NOT NULL,
    incident_id integer NOT NULL,
    message text NOT NULL,
    status character varying(20) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    is_public boolean DEFAULT true NOT NULL
);


--
-- Name: incident_updates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_updates_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_updates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_updates_id_seq OWNED BY public.incident_updates.id;


--
-- Name: incidents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incidents (
    id integer NOT NULL,
    org_id integer NOT NULL,
    monitor_id integer,
    title character varying(255) NOT NULL,
    severity character varying(20) DEFAULT 'major'::character varying NOT NULL,
    status character varying(20) DEFAULT 'investigating'::character varying NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    resolved_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    acknowledged_at timestamp with time zone,
    acknowledged_by integer,
    heartbeat_id integer,
    current_escalation_step integer DEFAULT 0 NOT NULL,
    last_escalated_at timestamp with time zone,
    fingerprint character varying(64),
    suppressed_by_dependency boolean,
    kind character varying(32)
);


--
-- Name: incidents_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incidents_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incidents_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incidents_id_seq OWNED BY public.incidents.id;


--
-- Name: maintenance_notices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.maintenance_notices (
    id integer NOT NULL,
    org_id integer NOT NULL,
    window_id integer NOT NULL,
    kind character varying(20) NOT NULL,
    scheduled_for timestamp with time zone NOT NULL,
    status character varying(16) DEFAULT 'pending'::character varying NOT NULL,
    sent_at timestamp with time zone,
    error_message text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: maintenance_notices_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.maintenance_notices_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: maintenance_notices_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.maintenance_notices_id_seq OWNED BY public.maintenance_notices.id;


--
-- Name: maintenance_windows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.maintenance_windows (
    id integer NOT NULL,
    org_id integer NOT NULL,
    monitor_id integer,
    title character varying(255) NOT NULL,
    starts_at timestamp with time zone NOT NULL,
    ends_at timestamp with time zone NOT NULL,
    created_by integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    recurrence character varying(16) DEFAULT 'none'::character varying NOT NULL,
    recurrence_interval integer DEFAULT 1 NOT NULL,
    recurrence_days character varying(64),
    recurrence_until timestamp with time zone,
    parent_id integer,
    is_public boolean DEFAULT true NOT NULL,
    notify_subscribers boolean DEFAULT false NOT NULL
);


--
-- Name: maintenance_windows_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.maintenance_windows_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: maintenance_windows_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.maintenance_windows_id_seq OWNED BY public.maintenance_windows.id;


--
-- Name: memberships; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.memberships (
    id integer NOT NULL,
    user_id integer NOT NULL,
    org_id integer NOT NULL,
    role character varying(20) DEFAULT 'member'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: memberships_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.memberships_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: memberships_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.memberships_id_seq OWNED BY public.memberships.id;


--
-- Name: mfa_login_challenges; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mfa_login_challenges (
    id integer NOT NULL,
    user_id integer NOT NULL,
    jti character varying(36) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    failed_attempts integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: mfa_login_challenges_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.mfa_login_challenges_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: mfa_login_challenges_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.mfa_login_challenges_id_seq OWNED BY public.mfa_login_challenges.id;


--
-- Name: monitor_dependencies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitor_dependencies (
    id integer NOT NULL,
    org_id integer NOT NULL,
    monitor_id integer NOT NULL,
    depends_on_monitor_id integer NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: monitor_dependencies_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.monitor_dependencies_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: monitor_dependencies_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.monitor_dependencies_id_seq OWNED BY public.monitor_dependencies.id;


--
-- Name: monitor_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitor_groups (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    slug character varying(120) NOT NULL,
    description text,
    color character varying(32) DEFAULT '#3b82f6'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: monitor_groups_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.monitor_groups_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: monitor_groups_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.monitor_groups_id_seq OWNED BY public.monitor_groups.id;


--
-- Name: monitor_revisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitor_revisions (
    id integer NOT NULL,
    org_id integer NOT NULL,
    monitor_id integer NOT NULL,
    version integer NOT NULL,
    snapshot text NOT NULL,
    changed_by_id integer,
    change_summary character varying(500) NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: monitor_revisions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.monitor_revisions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: monitor_revisions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.monitor_revisions_id_seq OWNED BY public.monitor_revisions.id;


--
-- Name: monitors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitors (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    url character varying(2048) NOT NULL,
    method character varying(10) DEFAULT 'GET'::character varying NOT NULL,
    interval_seconds integer DEFAULT 60 NOT NULL,
    timeout_ms integer DEFAULT 10000 NOT NULL,
    expected_status integer DEFAULT 200 NOT NULL,
    keyword character varying(255),
    is_active boolean DEFAULT true NOT NULL,
    last_status character varying(10),
    last_latency_ms integer,
    last_checked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    monitor_type character varying(8) DEFAULT 'http'::character varying NOT NULL,
    ssl_expiry_warn_days integer DEFAULT 14,
    request_headers_json text,
    request_body text,
    json_path_assertion character varying(255),
    degraded_threshold_ms integer,
    escalation_policy_id integer,
    regions_json text DEFAULT '["us-east"]'::text,
    failure_threshold integer DEFAULT 1 NOT NULL,
    group_id integer,
    tags text DEFAULT '[]'::text NOT NULL,
    dns_record_type character varying(8) DEFAULT 'A'::character varying NOT NULL,
    dns_expected_value character varying(255),
    probe_agent_id integer,
    grpc_method character varying(255),
    grpc_use_tls boolean,
    udp_payload text,
    udp_expected_response character varying(255),
    browser_steps_json text,
    claim_token character varying(64),
    claim_worker_id character varying(64),
    claim_expires_at timestamp with time zone
);


--
-- Name: monitors_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.monitors_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: monitors_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.monitors_id_seq OWNED BY public.monitors.id;


--
-- Name: notification_deliveries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_deliveries (
    id integer NOT NULL,
    org_id integer NOT NULL,
    channel_id integer,
    incident_id integer,
    channel_type character varying(10) NOT NULL,
    event_type character varying(64) NOT NULL,
    status character varying(16) DEFAULT 'failed'::character varying NOT NULL,
    attempt integer DEFAULT 1 NOT NULL,
    group_id character varying(36),
    next_attempt_at timestamp with time zone,
    error_message text,
    response_status integer,
    payload_json text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: notification_deliveries_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.notification_deliveries_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_deliveries_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.notification_deliveries_id_seq OWNED BY public.notification_deliveries.id;


--
-- Name: oidc_login_flows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.oidc_login_flows (
    id integer NOT NULL,
    provider_id integer NOT NULL,
    purpose character varying(16) DEFAULT 'login'::character varying NOT NULL,
    state_hash character varying(64) NOT NULL,
    code_verifier_encrypted text NOT NULL,
    nonce_hash character varying(64) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    failed_attempts integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: oidc_login_flows_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.oidc_login_flows_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: oidc_login_flows_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.oidc_login_flows_id_seq OWNED BY public.oidc_login_flows.id;


--
-- Name: oidc_pending_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.oidc_pending_links (
    id integer NOT NULL,
    provider_id integer NOT NULL,
    token_hash character varying(64) NOT NULL,
    subject character varying(255) NOT NULL,
    issuer character varying(2048) NOT NULL,
    email character varying(255) NOT NULL,
    full_name character varying(120) DEFAULT ''::character varying NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: oidc_pending_links_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.oidc_pending_links_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: oidc_pending_links_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.oidc_pending_links_id_seq OWNED BY public.oidc_pending_links.id;


--
-- Name: oidc_providers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.oidc_providers (
    id integer NOT NULL,
    org_id integer NOT NULL,
    slug character varying(64) NOT NULL,
    display_name character varying(120) NOT NULL,
    issuer_url character varying(2048) NOT NULL,
    client_id character varying(255) NOT NULL,
    client_secret_encrypted text NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    scopes character varying(255) DEFAULT 'openid email profile'::character varying NOT NULL,
    discovery_verified_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: oidc_providers_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.oidc_providers_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: oidc_providers_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.oidc_providers_id_seq OWNED BY public.oidc_providers.id;


--
-- Name: oncall_overrides; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.oncall_overrides (
    id integer NOT NULL,
    schedule_id integer NOT NULL,
    responder_name character varying(120) NOT NULL,
    responder_email character varying(255) NOT NULL,
    starts_at timestamp with time zone NOT NULL,
    ends_at timestamp with time zone NOT NULL,
    reason character varying(255),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: oncall_overrides_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.oncall_overrides_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: oncall_overrides_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.oncall_overrides_id_seq OWNED BY public.oncall_overrides.id;


--
-- Name: oncall_schedules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.oncall_schedules (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    timezone character varying(64) DEFAULT 'UTC'::character varying NOT NULL,
    rotation_type character varying(16) DEFAULT 'weekly'::character varying NOT NULL,
    handoff_hour_utc integer DEFAULT 9 NOT NULL,
    participants_json text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    calendar_token character varying(64)
);


--
-- Name: oncall_schedules_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.oncall_schedules_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: oncall_schedules_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.oncall_schedules_id_seq OWNED BY public.oncall_schedules.id;


--
-- Name: org_billing; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.org_billing (
    id integer NOT NULL,
    org_id integer NOT NULL,
    stripe_customer_id character varying(64),
    stripe_subscription_id character varying(64),
    status character varying(30),
    price_id character varying(64),
    plan_tier character varying(20),
    current_period_end timestamp with time zone,
    trial_end timestamp with time zone,
    cancel_at_period_end boolean DEFAULT false NOT NULL,
    seat_limit integer,
    quantity integer,
    last_event_created integer,
    updated_at timestamp with time zone DEFAULT now(),
    grace_until timestamp with time zone,
    grace_reminder_sent_at timestamp with time zone,
    trial_reminder_sent_at timestamp with time zone
);


--
-- Name: org_billing_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.org_billing_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: org_billing_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.org_billing_id_seq OWNED BY public.org_billing.id;


--
-- Name: org_invites; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.org_invites (
    id integer NOT NULL,
    org_id integer NOT NULL,
    email character varying(255) NOT NULL,
    role character varying(20) DEFAULT 'member'::character varying NOT NULL,
    token character varying(64) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    accepted_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    superseded_at timestamp with time zone
);


--
-- Name: org_invites_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.org_invites_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: org_invites_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.org_invites_id_seq OWNED BY public.org_invites.id;


--
-- Name: org_quotas; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.org_quotas (
    id integer NOT NULL,
    org_id integer NOT NULL,
    max_members integer DEFAULT 20 NOT NULL,
    max_webhooks integer DEFAULT 25 NOT NULL,
    max_status_subscribers integer DEFAULT 500 NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: org_quotas_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.org_quotas_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: org_quotas_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.org_quotas_id_seq OWNED BY public.org_quotas.id;


--
-- Name: org_retention_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.org_retention_settings (
    id integer NOT NULL,
    org_id integer NOT NULL,
    check_results_days integer,
    synthetic_runs_days integer,
    webhook_deliveries_days integer,
    notification_deliveries_days integer,
    subscriber_notifications_days integer,
    anomaly_events_days integer,
    audit_logs_days integer,
    report_runs_days integer,
    inbound_events_days integer,
    external_dependency_events_days integer,
    remediation_runs_days integer,
    agent_investigations_days integer,
    monitor_revisions_days integer,
    last_purged_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: org_retention_settings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.org_retention_settings_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: org_retention_settings_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.org_retention_settings_id_seq OWNED BY public.org_retention_settings.id;


--
-- Name: organizations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organizations (
    id integer NOT NULL,
    name character varying(120) NOT NULL,
    slug character varying(120) NOT NULL,
    plan character varying(20) DEFAULT 'free'::character varying NOT NULL,
    max_monitors integer DEFAULT 3 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    brand_color character varying(32) DEFAULT '#10b981'::character varying,
    logo_url character varying(2048),
    announcement_banner character varying(280)
);


--
-- Name: organizations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.organizations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: organizations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.organizations_id_seq OWNED BY public.organizations.id;


--
-- Name: postmortems; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.postmortems (
    id integer NOT NULL,
    org_id integer NOT NULL,
    incident_id integer NOT NULL,
    summary text,
    root_cause text,
    impact text,
    action_items_json text DEFAULT '[]'::text NOT NULL,
    is_public boolean DEFAULT false NOT NULL,
    published_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: postmortems_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.postmortems_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: postmortems_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.postmortems_id_seq OWNED BY public.postmortems.id;


--
-- Name: probe_agent_nonces; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.probe_agent_nonces (
    id integer NOT NULL,
    agent_id integer NOT NULL,
    nonce_hash character varying(64) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    expires_at timestamp with time zone NOT NULL
);


--
-- Name: probe_agent_nonces_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.probe_agent_nonces_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: probe_agent_nonces_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.probe_agent_nonces_id_seq OWNED BY public.probe_agent_nonces.id;


--
-- Name: probe_agents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.probe_agents (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    token_prefix character varying(32) NOT NULL,
    hashed_token character varying(64) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    last_seen_at timestamp with time zone,
    created_by_user_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    auth_mode character varying(16) DEFAULT 'legacy'::character varying NOT NULL,
    key_id character varying(32),
    signing_secret_encrypted text,
    signing_secret_prefix character varying(16),
    previous_key_id character varying(32),
    previous_signing_secret_encrypted text,
    previous_key_expires_at timestamp with time zone,
    enrollment_token_hash character varying(64),
    enrollment_expires_at timestamp with time zone,
    enrollment_used_at timestamp with time zone
);


--
-- Name: probe_agents_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.probe_agents_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: probe_agents_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.probe_agents_id_seq OWNED BY public.probe_agents.id;


--
-- Name: push_subscriptions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.push_subscriptions (
    id integer NOT NULL,
    org_id integer NOT NULL,
    user_id integer NOT NULL,
    endpoint text NOT NULL,
    p256dh text NOT NULL,
    auth_encrypted text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_used_at timestamp with time zone
);


--
-- Name: push_subscriptions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.push_subscriptions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: push_subscriptions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.push_subscriptions_id_seq OWNED BY public.push_subscriptions.id;


--
-- Name: refresh_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.refresh_tokens (
    id integer NOT NULL,
    user_id integer NOT NULL,
    jti character varying(36) NOT NULL,
    family_id character varying(36) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    revoked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: refresh_tokens_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.refresh_tokens_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: refresh_tokens_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.refresh_tokens_id_seq OWNED BY public.refresh_tokens.id;


--
-- Name: remediation_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.remediation_actions (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    monitor_id integer,
    trigger character varying(40) DEFAULT 'incident_opened'::character varying NOT NULL,
    action_type character varying(20) DEFAULT 'webhook'::character varying NOT NULL,
    url character varying(2048) NOT NULL,
    method character varying(10) DEFAULT 'POST'::character varying NOT NULL,
    headers text,
    body_template text,
    cooldown_seconds integer DEFAULT 0 NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: remediation_actions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.remediation_actions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: remediation_actions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.remediation_actions_id_seq OWNED BY public.remediation_actions.id;


--
-- Name: remediation_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.remediation_runs (
    id integer NOT NULL,
    action_id integer NOT NULL,
    incident_id integer,
    status character varying(20) NOT NULL,
    response_code integer,
    duration_ms integer,
    error text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: remediation_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.remediation_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: remediation_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.remediation_runs_id_seq OWNED BY public.remediation_runs.id;


--
-- Name: report_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.report_runs (
    id integer NOT NULL,
    report_id integer NOT NULL,
    period_start timestamp with time zone NOT NULL,
    period_end timestamp with time zone NOT NULL,
    summary_json text DEFAULT '{}'::text NOT NULL,
    status character varying(20) DEFAULT 'completed'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: report_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.report_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: report_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.report_runs_id_seq OWNED BY public.report_runs.id;


--
-- Name: routing_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.routing_rules (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    priority integer DEFAULT 100 NOT NULL,
    match_severity character varying(20),
    match_tag character varying(120),
    target_channel character varying(40) DEFAULT 'email'::character varying NOT NULL,
    target_config_json text DEFAULT '{}'::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: routing_rules_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.routing_rules_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: routing_rules_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.routing_rules_id_seq OWNED BY public.routing_rules.id;


--
-- Name: runbooks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.runbooks (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    slug character varying(120) NOT NULL,
    description text,
    steps_json text DEFAULT '[]'::text NOT NULL,
    trigger_monitor_id integer,
    auto_attach boolean DEFAULT false NOT NULL,
    created_by_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: runbooks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.runbooks_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: runbooks_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.runbooks_id_seq OWNED BY public.runbooks.id;


--
-- Name: saved_searches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.saved_searches (
    id integer NOT NULL,
    org_id integer NOT NULL,
    user_id integer NOT NULL,
    name character varying(120) NOT NULL,
    query character varying(500) NOT NULL,
    entity_types_json text DEFAULT '["monitors","incidents","services","runbooks"]'::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: saved_searches_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.saved_searches_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: saved_searches_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.saved_searches_id_seq OWNED BY public.saved_searches.id;


--
-- Name: scheduled_reports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheduled_reports (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    cadence character varying(20) NOT NULL,
    report_type character varying(30) NOT NULL,
    recipients_json text DEFAULT '[]'::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    last_sent_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: scheduled_reports_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.scheduled_reports_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: scheduled_reports_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.scheduled_reports_id_seq OWNED BY public.scheduled_reports.id;


--
-- Name: service_cost_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_cost_profiles (
    id integer NOT NULL,
    org_id integer NOT NULL,
    service_id integer,
    name character varying(120) NOT NULL,
    cost_per_minute_usd double precision DEFAULT '100'::double precision NOT NULL,
    sla_penalty_per_hour_usd double precision DEFAULT '0'::double precision NOT NULL,
    affected_users_estimate integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: service_cost_profiles_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.service_cost_profiles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: service_cost_profiles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.service_cost_profiles_id_seq OWNED BY public.service_cost_profiles.id;


--
-- Name: service_dependencies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_dependencies (
    id integer NOT NULL,
    org_id integer NOT NULL,
    service_id integer NOT NULL,
    depends_on_service_id integer NOT NULL,
    relationship_type character varying(20) DEFAULT 'hard'::character varying NOT NULL
);


--
-- Name: service_dependencies_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.service_dependencies_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: service_dependencies_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.service_dependencies_id_seq OWNED BY public.service_dependencies.id;


--
-- Name: service_monitors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_monitors (
    id integer NOT NULL,
    service_id integer NOT NULL,
    monitor_id integer NOT NULL
);


--
-- Name: service_monitors_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.service_monitors_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: service_monitors_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.service_monitors_id_seq OWNED BY public.service_monitors.id;


--
-- Name: services; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.services (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    slug character varying(120) NOT NULL,
    tier character varying(20) DEFAULT 'tier2'::character varying NOT NULL,
    owner_email character varying(255),
    repo_url character varying(2048),
    description text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: services_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.services_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: services_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.services_id_seq OWNED BY public.services.id;


--
-- Name: sla_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sla_policies (
    id integer NOT NULL,
    org_id integer NOT NULL,
    severity character varying(20) NOT NULL,
    ack_target_minutes integer DEFAULT 15 NOT NULL,
    resolve_target_minutes integer DEFAULT 120 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: sla_policies_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.sla_policies_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: sla_policies_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.sla_policies_id_seq OWNED BY public.sla_policies.id;


--
-- Name: slo_targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.slo_targets (
    id integer NOT NULL,
    org_id integer NOT NULL,
    monitor_id integer NOT NULL,
    name character varying(120) NOT NULL,
    target_pct double precision NOT NULL,
    window_days integer DEFAULT 30 NOT NULL,
    burn_rate_threshold double precision DEFAULT 2.0 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: slo_targets_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.slo_targets_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: slo_targets_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.slo_targets_id_seq OWNED BY public.slo_targets.id;


--
-- Name: status_subscribers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.status_subscribers (
    id integer NOT NULL,
    org_id integer NOT NULL,
    endpoint character varying(500) NOT NULL,
    unsubscribe_token character varying(64) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    channel character varying(16) DEFAULT 'email'::character varying NOT NULL,
    confirm_token character varying(64)
);


--
-- Name: status_subscribers_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.status_subscribers_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: status_subscribers_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.status_subscribers_id_seq OWNED BY public.status_subscribers.id;


--
-- Name: stripe_webhook_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stripe_webhook_events (
    id integer NOT NULL,
    stripe_event_id character varying(64) NOT NULL,
    event_type character varying(64) NOT NULL,
    org_id integer,
    processed_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: stripe_webhook_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.stripe_webhook_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: stripe_webhook_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.stripe_webhook_events_id_seq OWNED BY public.stripe_webhook_events.id;


--
-- Name: subscriber_notifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subscriber_notifications (
    id integer NOT NULL,
    subscriber_id integer NOT NULL,
    incident_id integer NOT NULL,
    status character varying(16) DEFAULT 'queued'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp with time zone,
    last_error text,
    delivered_at timestamp with time zone,
    event_type character varying(64) DEFAULT 'incident.opened'::character varying NOT NULL
);


--
-- Name: subscriber_notifications_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.subscriber_notifications_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: subscriber_notifications_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.subscriber_notifications_id_seq OWNED BY public.subscriber_notifications.id;


--
-- Name: synthetic_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.synthetic_runs (
    id integer NOT NULL,
    workflow_id integer NOT NULL,
    status character varying(10) NOT NULL,
    total_duration_ms integer DEFAULT 0 NOT NULL,
    step_results_json text DEFAULT '[]'::text NOT NULL,
    error_message text,
    ran_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: synthetic_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.synthetic_runs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: synthetic_runs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.synthetic_runs_id_seq OWNED BY public.synthetic_runs.id;


--
-- Name: synthetic_workflows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.synthetic_workflows (
    id integer NOT NULL,
    org_id integer NOT NULL,
    name character varying(120) NOT NULL,
    interval_seconds integer DEFAULT 300 NOT NULL,
    steps_json text DEFAULT '[]'::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    last_status character varying(10),
    last_duration_ms integer,
    last_run_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: synthetic_workflows_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.synthetic_workflows_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: synthetic_workflows_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.synthetic_workflows_id_seq OWNED BY public.synthetic_workflows.id;


--
-- Name: tracked_certificates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tracked_certificates (
    id integer NOT NULL,
    org_id integer NOT NULL,
    hostname character varying(255) NOT NULL,
    port integer DEFAULT 443 NOT NULL,
    issuer character varying(255),
    subject character varying(255),
    expires_at timestamp with time zone,
    warn_days_before integer DEFAULT 30 NOT NULL,
    status character varying(20) DEFAULT 'valid'::character varying NOT NULL,
    last_checked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: tracked_certificates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.tracked_certificates_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: tracked_certificates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.tracked_certificates_id_seq OWNED BY public.tracked_certificates.id;


--
-- Name: user_mfa_backup_codes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_mfa_backup_codes (
    id integer NOT NULL,
    user_id integer NOT NULL,
    code_hash character varying(64) NOT NULL,
    used_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: user_mfa_backup_codes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_mfa_backup_codes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_mfa_backup_codes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_mfa_backup_codes_id_seq OWNED BY public.user_mfa_backup_codes.id;


--
-- Name: user_oidc_identities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_oidc_identities (
    id integer NOT NULL,
    user_id integer NOT NULL,
    provider_id integer NOT NULL,
    issuer character varying(2048) NOT NULL,
    subject character varying(255) NOT NULL,
    email_at_link character varying(255),
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: user_oidc_identities_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_oidc_identities_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_oidc_identities_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_oidc_identities_id_seq OWNED BY public.user_oidc_identities.id;


--
-- Name: user_totp_secrets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_totp_secrets (
    id integer NOT NULL,
    user_id integer NOT NULL,
    secret_encrypted text NOT NULL,
    confirmed_at timestamp with time zone,
    last_verified_step bigint,
    failed_attempts integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: user_totp_secrets_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_totp_secrets_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_totp_secrets_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_totp_secrets_id_seq OWNED BY public.user_totp_secrets.id;


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id integer NOT NULL,
    email character varying(255) NOT NULL,
    hashed_password character varying(255) NOT NULL,
    full_name character varying(120) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: webhook_deliveries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.webhook_deliveries (
    id integer NOT NULL,
    endpoint_id integer NOT NULL,
    event_type character varying(64) NOT NULL,
    payload_json text NOT NULL,
    response_status integer,
    success boolean NOT NULL,
    error_message text,
    delivered_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    attempt integer DEFAULT 1 NOT NULL,
    status character varying(16) DEFAULT 'failed'::character varying NOT NULL,
    group_id character varying(36),
    next_attempt_at timestamp with time zone,
    duration_ms integer
);


--
-- Name: webhook_deliveries_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.webhook_deliveries_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: webhook_deliveries_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.webhook_deliveries_id_seq OWNED BY public.webhook_deliveries.id;


--
-- Name: webhook_endpoints; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.webhook_endpoints (
    id integer NOT NULL,
    org_id integer NOT NULL,
    url character varying(2048) NOT NULL,
    secret character varying(128) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    name character varying(120),
    events_json text,
    max_attempts integer DEFAULT 5 NOT NULL
);


--
-- Name: webhook_endpoints_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.webhook_endpoints_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: webhook_endpoints_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.webhook_endpoints_id_seq OWNED BY public.webhook_endpoints.id;


--
-- Name: worker_leases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.worker_leases (
    id integer NOT NULL,
    name character varying(64) NOT NULL,
    holder_token character varying(64),
    worker_id character varying(64),
    acquired_at timestamp with time zone DEFAULT now(),
    expires_at timestamp with time zone
);


--
-- Name: worker_leases_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.worker_leases_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: worker_leases_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.worker_leases_id_seq OWNED BY public.worker_leases.id;


--
-- Name: action_items id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_items ALTER COLUMN id SET DEFAULT nextval('public.action_items_id_seq'::regclass);


--
-- Name: agent_investigation_steps id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigation_steps ALTER COLUMN id SET DEFAULT nextval('public.agent_investigation_steps_id_seq'::regclass);


--
-- Name: agent_investigations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigations ALTER COLUMN id SET DEFAULT nextval('public.agent_investigations_id_seq'::regclass);


--
-- Name: agent_proposed_actions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_proposed_actions ALTER COLUMN id SET DEFAULT nextval('public.agent_proposed_actions_id_seq'::regclass);


--
-- Name: alert_channels id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_channels ALTER COLUMN id SET DEFAULT nextval('public.alert_channels_id_seq'::regclass);


--
-- Name: alert_silences id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_silences ALTER COLUMN id SET DEFAULT nextval('public.alert_silences_id_seq'::regclass);


--
-- Name: anomaly_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_events ALTER COLUMN id SET DEFAULT nextval('public.anomaly_events_id_seq'::regclass);


--
-- Name: anomaly_rules id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_rules ALTER COLUMN id SET DEFAULT nextval('public.anomaly_rules_id_seq'::regclass);


--
-- Name: api_keys id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys ALTER COLUMN id SET DEFAULT nextval('public.api_keys_id_seq'::regclass);


--
-- Name: audit_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs ALTER COLUMN id SET DEFAULT nextval('public.audit_logs_id_seq'::regclass);


--
-- Name: browser_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.browser_runs ALTER COLUMN id SET DEFAULT nextval('public.browser_runs_id_seq'::regclass);


--
-- Name: chaos_drills id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chaos_drills ALTER COLUMN id SET DEFAULT nextval('public.chaos_drills_id_seq'::regclass);


--
-- Name: check_results id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.check_results ALTER COLUMN id SET DEFAULT nextval('public.check_results_id_seq'::regclass);


--
-- Name: config_snapshots id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_snapshots ALTER COLUMN id SET DEFAULT nextval('public.config_snapshots_id_seq'::regclass);


--
-- Name: custom_dashboards id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_dashboards ALTER COLUMN id SET DEFAULT nextval('public.custom_dashboards_id_seq'::regclass);


--
-- Name: deployments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments ALTER COLUMN id SET DEFAULT nextval('public.deployments_id_seq'::regclass);


--
-- Name: escalation_policies id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escalation_policies ALTER COLUMN id SET DEFAULT nextval('public.escalation_policies_id_seq'::regclass);


--
-- Name: escalation_steps id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escalation_steps ALTER COLUMN id SET DEFAULT nextval('public.escalation_steps_id_seq'::regclass);


--
-- Name: external_dependencies id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_dependencies ALTER COLUMN id SET DEFAULT nextval('public.external_dependencies_id_seq'::regclass);


--
-- Name: external_dependency_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_dependency_events ALTER COLUMN id SET DEFAULT nextval('public.external_dependency_events_id_seq'::regclass);


--
-- Name: heartbeats id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.heartbeats ALTER COLUMN id SET DEFAULT nextval('public.heartbeats_id_seq'::regclass);


--
-- Name: inbound_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_events ALTER COLUMN id SET DEFAULT nextval('public.inbound_events_id_seq'::regclass);


--
-- Name: inbound_integrations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_integrations ALTER COLUMN id SET DEFAULT nextval('public.inbound_integrations_id_seq'::regclass);


--
-- Name: incident_clusters id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_clusters ALTER COLUMN id SET DEFAULT nextval('public.incident_clusters_id_seq'::regclass);


--
-- Name: incident_comment_mentions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comment_mentions ALTER COLUMN id SET DEFAULT nextval('public.incident_comment_mentions_id_seq'::regclass);


--
-- Name: incident_comments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comments ALTER COLUMN id SET DEFAULT nextval('public.incident_comments_id_seq'::regclass);


--
-- Name: incident_roles id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_roles ALTER COLUMN id SET DEFAULT nextval('public.incident_roles_id_seq'::regclass);


--
-- Name: incident_runbook_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_runbook_runs ALTER COLUMN id SET DEFAULT nextval('public.incident_runbook_runs_id_seq'::regclass);


--
-- Name: incident_templates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_templates ALTER COLUMN id SET DEFAULT nextval('public.incident_templates_id_seq'::regclass);


--
-- Name: incident_updates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_updates ALTER COLUMN id SET DEFAULT nextval('public.incident_updates_id_seq'::regclass);


--
-- Name: incidents id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incidents ALTER COLUMN id SET DEFAULT nextval('public.incidents_id_seq'::regclass);


--
-- Name: maintenance_notices id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_notices ALTER COLUMN id SET DEFAULT nextval('public.maintenance_notices_id_seq'::regclass);


--
-- Name: maintenance_windows id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_windows ALTER COLUMN id SET DEFAULT nextval('public.maintenance_windows_id_seq'::regclass);


--
-- Name: memberships id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memberships ALTER COLUMN id SET DEFAULT nextval('public.memberships_id_seq'::regclass);


--
-- Name: mfa_login_challenges id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mfa_login_challenges ALTER COLUMN id SET DEFAULT nextval('public.mfa_login_challenges_id_seq'::regclass);


--
-- Name: monitor_dependencies id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_dependencies ALTER COLUMN id SET DEFAULT nextval('public.monitor_dependencies_id_seq'::regclass);


--
-- Name: monitor_groups id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_groups ALTER COLUMN id SET DEFAULT nextval('public.monitor_groups_id_seq'::regclass);


--
-- Name: monitor_revisions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_revisions ALTER COLUMN id SET DEFAULT nextval('public.monitor_revisions_id_seq'::regclass);


--
-- Name: monitors id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitors ALTER COLUMN id SET DEFAULT nextval('public.monitors_id_seq'::regclass);


--
-- Name: notification_deliveries id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries ALTER COLUMN id SET DEFAULT nextval('public.notification_deliveries_id_seq'::regclass);


--
-- Name: oidc_login_flows id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_login_flows ALTER COLUMN id SET DEFAULT nextval('public.oidc_login_flows_id_seq'::regclass);


--
-- Name: oidc_pending_links id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_pending_links ALTER COLUMN id SET DEFAULT nextval('public.oidc_pending_links_id_seq'::regclass);


--
-- Name: oidc_providers id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_providers ALTER COLUMN id SET DEFAULT nextval('public.oidc_providers_id_seq'::regclass);


--
-- Name: oncall_overrides id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oncall_overrides ALTER COLUMN id SET DEFAULT nextval('public.oncall_overrides_id_seq'::regclass);


--
-- Name: oncall_schedules id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oncall_schedules ALTER COLUMN id SET DEFAULT nextval('public.oncall_schedules_id_seq'::regclass);


--
-- Name: org_billing id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_billing ALTER COLUMN id SET DEFAULT nextval('public.org_billing_id_seq'::regclass);


--
-- Name: org_invites id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_invites ALTER COLUMN id SET DEFAULT nextval('public.org_invites_id_seq'::regclass);


--
-- Name: org_quotas id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_quotas ALTER COLUMN id SET DEFAULT nextval('public.org_quotas_id_seq'::regclass);


--
-- Name: org_retention_settings id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_retention_settings ALTER COLUMN id SET DEFAULT nextval('public.org_retention_settings_id_seq'::regclass);


--
-- Name: organizations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations ALTER COLUMN id SET DEFAULT nextval('public.organizations_id_seq'::regclass);


--
-- Name: postmortems id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.postmortems ALTER COLUMN id SET DEFAULT nextval('public.postmortems_id_seq'::regclass);


--
-- Name: probe_agent_nonces id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agent_nonces ALTER COLUMN id SET DEFAULT nextval('public.probe_agent_nonces_id_seq'::regclass);


--
-- Name: probe_agents id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agents ALTER COLUMN id SET DEFAULT nextval('public.probe_agents_id_seq'::regclass);


--
-- Name: push_subscriptions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.push_subscriptions ALTER COLUMN id SET DEFAULT nextval('public.push_subscriptions_id_seq'::regclass);


--
-- Name: refresh_tokens id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refresh_tokens ALTER COLUMN id SET DEFAULT nextval('public.refresh_tokens_id_seq'::regclass);


--
-- Name: remediation_actions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_actions ALTER COLUMN id SET DEFAULT nextval('public.remediation_actions_id_seq'::regclass);


--
-- Name: remediation_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_runs ALTER COLUMN id SET DEFAULT nextval('public.remediation_runs_id_seq'::regclass);


--
-- Name: report_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_runs ALTER COLUMN id SET DEFAULT nextval('public.report_runs_id_seq'::regclass);


--
-- Name: routing_rules id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.routing_rules ALTER COLUMN id SET DEFAULT nextval('public.routing_rules_id_seq'::regclass);


--
-- Name: runbooks id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.runbooks ALTER COLUMN id SET DEFAULT nextval('public.runbooks_id_seq'::regclass);


--
-- Name: saved_searches id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_searches ALTER COLUMN id SET DEFAULT nextval('public.saved_searches_id_seq'::regclass);


--
-- Name: scheduled_reports id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_reports ALTER COLUMN id SET DEFAULT nextval('public.scheduled_reports_id_seq'::regclass);


--
-- Name: service_cost_profiles id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_cost_profiles ALTER COLUMN id SET DEFAULT nextval('public.service_cost_profiles_id_seq'::regclass);


--
-- Name: service_dependencies id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_dependencies ALTER COLUMN id SET DEFAULT nextval('public.service_dependencies_id_seq'::regclass);


--
-- Name: service_monitors id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_monitors ALTER COLUMN id SET DEFAULT nextval('public.service_monitors_id_seq'::regclass);


--
-- Name: services id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.services ALTER COLUMN id SET DEFAULT nextval('public.services_id_seq'::regclass);


--
-- Name: sla_policies id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sla_policies ALTER COLUMN id SET DEFAULT nextval('public.sla_policies_id_seq'::regclass);


--
-- Name: slo_targets id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.slo_targets ALTER COLUMN id SET DEFAULT nextval('public.slo_targets_id_seq'::regclass);


--
-- Name: status_subscribers id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.status_subscribers ALTER COLUMN id SET DEFAULT nextval('public.status_subscribers_id_seq'::regclass);


--
-- Name: stripe_webhook_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stripe_webhook_events ALTER COLUMN id SET DEFAULT nextval('public.stripe_webhook_events_id_seq'::regclass);


--
-- Name: subscriber_notifications id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriber_notifications ALTER COLUMN id SET DEFAULT nextval('public.subscriber_notifications_id_seq'::regclass);


--
-- Name: synthetic_runs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.synthetic_runs ALTER COLUMN id SET DEFAULT nextval('public.synthetic_runs_id_seq'::regclass);


--
-- Name: synthetic_workflows id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.synthetic_workflows ALTER COLUMN id SET DEFAULT nextval('public.synthetic_workflows_id_seq'::regclass);


--
-- Name: tracked_certificates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tracked_certificates ALTER COLUMN id SET DEFAULT nextval('public.tracked_certificates_id_seq'::regclass);


--
-- Name: user_mfa_backup_codes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_mfa_backup_codes ALTER COLUMN id SET DEFAULT nextval('public.user_mfa_backup_codes_id_seq'::regclass);


--
-- Name: user_oidc_identities id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_oidc_identities ALTER COLUMN id SET DEFAULT nextval('public.user_oidc_identities_id_seq'::regclass);


--
-- Name: user_totp_secrets id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_totp_secrets ALTER COLUMN id SET DEFAULT nextval('public.user_totp_secrets_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: webhook_deliveries id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries ALTER COLUMN id SET DEFAULT nextval('public.webhook_deliveries_id_seq'::regclass);


--
-- Name: webhook_endpoints id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints ALTER COLUMN id SET DEFAULT nextval('public.webhook_endpoints_id_seq'::regclass);


--
-- Name: worker_leases id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.worker_leases ALTER COLUMN id SET DEFAULT nextval('public.worker_leases_id_seq'::regclass);


--
-- Name: action_items action_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_items
    ADD CONSTRAINT action_items_pkey PRIMARY KEY (id);


--
-- Name: agent_investigation_steps agent_investigation_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigation_steps
    ADD CONSTRAINT agent_investigation_steps_pkey PRIMARY KEY (id);


--
-- Name: agent_investigations agent_investigations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigations
    ADD CONSTRAINT agent_investigations_pkey PRIMARY KEY (id);


--
-- Name: agent_proposed_actions agent_proposed_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_proposed_actions
    ADD CONSTRAINT agent_proposed_actions_pkey PRIMARY KEY (id);


--
-- Name: alert_channels alert_channels_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_channels
    ADD CONSTRAINT alert_channels_pkey PRIMARY KEY (id);


--
-- Name: alert_silences alert_silences_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_silences
    ADD CONSTRAINT alert_silences_pkey PRIMARY KEY (id);


--
-- Name: anomaly_events anomaly_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_events
    ADD CONSTRAINT anomaly_events_pkey PRIMARY KEY (id);


--
-- Name: anomaly_rules anomaly_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_rules
    ADD CONSTRAINT anomaly_rules_pkey PRIMARY KEY (id);


--
-- Name: api_keys api_keys_hashed_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_hashed_key_key UNIQUE (hashed_key);


--
-- Name: api_keys api_keys_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_pkey PRIMARY KEY (id);


--
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (id);


--
-- Name: browser_runs browser_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.browser_runs
    ADD CONSTRAINT browser_runs_pkey PRIMARY KEY (id);


--
-- Name: chaos_drills chaos_drills_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chaos_drills
    ADD CONSTRAINT chaos_drills_pkey PRIMARY KEY (id);


--
-- Name: check_results check_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.check_results
    ADD CONSTRAINT check_results_pkey PRIMARY KEY (id);


--
-- Name: config_snapshots config_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_snapshots
    ADD CONSTRAINT config_snapshots_pkey PRIMARY KEY (id);


--
-- Name: custom_dashboards custom_dashboards_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_dashboards
    ADD CONSTRAINT custom_dashboards_pkey PRIMARY KEY (id);


--
-- Name: deployments deployments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments
    ADD CONSTRAINT deployments_pkey PRIMARY KEY (id);


--
-- Name: escalation_policies escalation_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escalation_policies
    ADD CONSTRAINT escalation_policies_pkey PRIMARY KEY (id);


--
-- Name: escalation_steps escalation_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escalation_steps
    ADD CONSTRAINT escalation_steps_pkey PRIMARY KEY (id);


--
-- Name: external_dependencies external_dependencies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_dependencies
    ADD CONSTRAINT external_dependencies_pkey PRIMARY KEY (id);


--
-- Name: external_dependency_events external_dependency_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_dependency_events
    ADD CONSTRAINT external_dependency_events_pkey PRIMARY KEY (id);


--
-- Name: heartbeats heartbeats_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.heartbeats
    ADD CONSTRAINT heartbeats_pkey PRIMARY KEY (id);


--
-- Name: heartbeats heartbeats_token_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.heartbeats
    ADD CONSTRAINT heartbeats_token_key UNIQUE (token);


--
-- Name: inbound_events inbound_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_events
    ADD CONSTRAINT inbound_events_pkey PRIMARY KEY (id);


--
-- Name: inbound_integrations inbound_integrations_ingest_token_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_integrations
    ADD CONSTRAINT inbound_integrations_ingest_token_key UNIQUE (ingest_token);


--
-- Name: inbound_integrations inbound_integrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_integrations
    ADD CONSTRAINT inbound_integrations_pkey PRIMARY KEY (id);


--
-- Name: incident_clusters incident_clusters_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_clusters
    ADD CONSTRAINT incident_clusters_pkey PRIMARY KEY (id);


--
-- Name: incident_comment_mentions incident_comment_mentions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comment_mentions
    ADD CONSTRAINT incident_comment_mentions_pkey PRIMARY KEY (id);


--
-- Name: incident_comments incident_comments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comments
    ADD CONSTRAINT incident_comments_pkey PRIMARY KEY (id);


--
-- Name: incident_roles incident_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_roles
    ADD CONSTRAINT incident_roles_pkey PRIMARY KEY (id);


--
-- Name: incident_runbook_runs incident_runbook_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_runbook_runs
    ADD CONSTRAINT incident_runbook_runs_pkey PRIMARY KEY (id);


--
-- Name: incident_templates incident_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_templates
    ADD CONSTRAINT incident_templates_pkey PRIMARY KEY (id);


--
-- Name: incident_updates incident_updates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_updates
    ADD CONSTRAINT incident_updates_pkey PRIMARY KEY (id);


--
-- Name: incidents incidents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incidents
    ADD CONSTRAINT incidents_pkey PRIMARY KEY (id);


--
-- Name: maintenance_notices maintenance_notices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_notices
    ADD CONSTRAINT maintenance_notices_pkey PRIMARY KEY (id);


--
-- Name: maintenance_windows maintenance_windows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_windows
    ADD CONSTRAINT maintenance_windows_pkey PRIMARY KEY (id);


--
-- Name: memberships memberships_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memberships
    ADD CONSTRAINT memberships_pkey PRIMARY KEY (id);


--
-- Name: mfa_login_challenges mfa_login_challenges_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mfa_login_challenges
    ADD CONSTRAINT mfa_login_challenges_pkey PRIMARY KEY (id);


--
-- Name: monitor_dependencies monitor_dependencies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_dependencies
    ADD CONSTRAINT monitor_dependencies_pkey PRIMARY KEY (id);


--
-- Name: monitor_groups monitor_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_groups
    ADD CONSTRAINT monitor_groups_pkey PRIMARY KEY (id);


--
-- Name: monitor_revisions monitor_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_revisions
    ADD CONSTRAINT monitor_revisions_pkey PRIMARY KEY (id);


--
-- Name: monitors monitors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitors
    ADD CONSTRAINT monitors_pkey PRIMARY KEY (id);


--
-- Name: notification_deliveries notification_deliveries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_pkey PRIMARY KEY (id);


--
-- Name: oidc_login_flows oidc_login_flows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_login_flows
    ADD CONSTRAINT oidc_login_flows_pkey PRIMARY KEY (id);


--
-- Name: oidc_pending_links oidc_pending_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_pending_links
    ADD CONSTRAINT oidc_pending_links_pkey PRIMARY KEY (id);


--
-- Name: oidc_providers oidc_providers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_providers
    ADD CONSTRAINT oidc_providers_pkey PRIMARY KEY (id);


--
-- Name: oncall_overrides oncall_overrides_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oncall_overrides
    ADD CONSTRAINT oncall_overrides_pkey PRIMARY KEY (id);


--
-- Name: oncall_schedules oncall_schedules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oncall_schedules
    ADD CONSTRAINT oncall_schedules_pkey PRIMARY KEY (id);


--
-- Name: org_billing org_billing_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_billing
    ADD CONSTRAINT org_billing_pkey PRIMARY KEY (id);


--
-- Name: org_invites org_invites_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_invites
    ADD CONSTRAINT org_invites_pkey PRIMARY KEY (id);


--
-- Name: org_invites org_invites_token_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_invites
    ADD CONSTRAINT org_invites_token_key UNIQUE (token);


--
-- Name: org_quotas org_quotas_org_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_quotas
    ADD CONSTRAINT org_quotas_org_id_key UNIQUE (org_id);


--
-- Name: org_quotas org_quotas_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_quotas
    ADD CONSTRAINT org_quotas_pkey PRIMARY KEY (id);


--
-- Name: org_retention_settings org_retention_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_retention_settings
    ADD CONSTRAINT org_retention_settings_pkey PRIMARY KEY (id);


--
-- Name: organizations organizations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations
    ADD CONSTRAINT organizations_pkey PRIMARY KEY (id);


--
-- Name: postmortems postmortems_incident_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.postmortems
    ADD CONSTRAINT postmortems_incident_id_key UNIQUE (incident_id);


--
-- Name: postmortems postmortems_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.postmortems
    ADD CONSTRAINT postmortems_pkey PRIMARY KEY (id);


--
-- Name: probe_agent_nonces probe_agent_nonces_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agent_nonces
    ADD CONSTRAINT probe_agent_nonces_pkey PRIMARY KEY (id);


--
-- Name: probe_agents probe_agents_hashed_token_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agents
    ADD CONSTRAINT probe_agents_hashed_token_key UNIQUE (hashed_token);


--
-- Name: probe_agents probe_agents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agents
    ADD CONSTRAINT probe_agents_pkey PRIMARY KEY (id);


--
-- Name: push_subscriptions push_subscriptions_endpoint_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.push_subscriptions
    ADD CONSTRAINT push_subscriptions_endpoint_key UNIQUE (endpoint);


--
-- Name: push_subscriptions push_subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.push_subscriptions
    ADD CONSTRAINT push_subscriptions_pkey PRIMARY KEY (id);


--
-- Name: refresh_tokens refresh_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refresh_tokens
    ADD CONSTRAINT refresh_tokens_pkey PRIMARY KEY (id);


--
-- Name: remediation_actions remediation_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_actions
    ADD CONSTRAINT remediation_actions_pkey PRIMARY KEY (id);


--
-- Name: remediation_runs remediation_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_runs
    ADD CONSTRAINT remediation_runs_pkey PRIMARY KEY (id);


--
-- Name: report_runs report_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_runs
    ADD CONSTRAINT report_runs_pkey PRIMARY KEY (id);


--
-- Name: routing_rules routing_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.routing_rules
    ADD CONSTRAINT routing_rules_pkey PRIMARY KEY (id);


--
-- Name: runbooks runbooks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.runbooks
    ADD CONSTRAINT runbooks_pkey PRIMARY KEY (id);


--
-- Name: saved_searches saved_searches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_searches
    ADD CONSTRAINT saved_searches_pkey PRIMARY KEY (id);


--
-- Name: scheduled_reports scheduled_reports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_reports
    ADD CONSTRAINT scheduled_reports_pkey PRIMARY KEY (id);


--
-- Name: service_cost_profiles service_cost_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_cost_profiles
    ADD CONSTRAINT service_cost_profiles_pkey PRIMARY KEY (id);


--
-- Name: service_dependencies service_dependencies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_dependencies
    ADD CONSTRAINT service_dependencies_pkey PRIMARY KEY (id);


--
-- Name: service_monitors service_monitors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_monitors
    ADD CONSTRAINT service_monitors_pkey PRIMARY KEY (id);


--
-- Name: services services_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.services
    ADD CONSTRAINT services_pkey PRIMARY KEY (id);


--
-- Name: sla_policies sla_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sla_policies
    ADD CONSTRAINT sla_policies_pkey PRIMARY KEY (id);


--
-- Name: slo_targets slo_targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.slo_targets
    ADD CONSTRAINT slo_targets_pkey PRIMARY KEY (id);


--
-- Name: status_subscribers status_subscribers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.status_subscribers
    ADD CONSTRAINT status_subscribers_pkey PRIMARY KEY (id);


--
-- Name: status_subscribers status_subscribers_unsubscribe_token_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.status_subscribers
    ADD CONSTRAINT status_subscribers_unsubscribe_token_key UNIQUE (unsubscribe_token);


--
-- Name: stripe_webhook_events stripe_webhook_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stripe_webhook_events
    ADD CONSTRAINT stripe_webhook_events_pkey PRIMARY KEY (id);


--
-- Name: subscriber_notifications subscriber_notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriber_notifications
    ADD CONSTRAINT subscriber_notifications_pkey PRIMARY KEY (id);


--
-- Name: synthetic_runs synthetic_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.synthetic_runs
    ADD CONSTRAINT synthetic_runs_pkey PRIMARY KEY (id);


--
-- Name: synthetic_workflows synthetic_workflows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.synthetic_workflows
    ADD CONSTRAINT synthetic_workflows_pkey PRIMARY KEY (id);


--
-- Name: tracked_certificates tracked_certificates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tracked_certificates
    ADD CONSTRAINT tracked_certificates_pkey PRIMARY KEY (id);


--
-- Name: incident_clusters uq_incident_clusters_org_fingerprint; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_clusters
    ADD CONSTRAINT uq_incident_clusters_org_fingerprint UNIQUE (org_id, fingerprint);


--
-- Name: incident_comment_mentions uq_incident_comment_mention; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comment_mentions
    ADD CONSTRAINT uq_incident_comment_mention UNIQUE (comment_id, mentioned_user_id);


--
-- Name: incident_roles uq_incident_roles_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_roles
    ADD CONSTRAINT uq_incident_roles_pair UNIQUE (incident_id, role);


--
-- Name: incident_runbook_runs uq_incident_runbook_runs_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_runbook_runs
    ADD CONSTRAINT uq_incident_runbook_runs_pair UNIQUE (incident_id, runbook_id);


--
-- Name: incident_templates uq_incident_templates_org_slug; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_templates
    ADD CONSTRAINT uq_incident_templates_org_slug UNIQUE (org_id, slug);


--
-- Name: maintenance_notices uq_maintenance_notice_kind; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_notices
    ADD CONSTRAINT uq_maintenance_notice_kind UNIQUE (window_id, kind);


--
-- Name: memberships uq_membership_user_org; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memberships
    ADD CONSTRAINT uq_membership_user_org UNIQUE (user_id, org_id);


--
-- Name: user_mfa_backup_codes uq_mfa_backup_codes_user_hash; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_mfa_backup_codes
    ADD CONSTRAINT uq_mfa_backup_codes_user_hash UNIQUE (user_id, code_hash);


--
-- Name: mfa_login_challenges uq_mfa_login_challenges_jti; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mfa_login_challenges
    ADD CONSTRAINT uq_mfa_login_challenges_jti UNIQUE (jti);


--
-- Name: monitor_dependencies uq_monitor_dependencies_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_dependencies
    ADD CONSTRAINT uq_monitor_dependencies_pair UNIQUE (monitor_id, depends_on_monitor_id);


--
-- Name: monitor_groups uq_monitor_groups_org_slug; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_groups
    ADD CONSTRAINT uq_monitor_groups_org_slug UNIQUE (org_id, slug);


--
-- Name: monitor_revisions uq_monitor_revisions_monitor_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_revisions
    ADD CONSTRAINT uq_monitor_revisions_monitor_version UNIQUE (monitor_id, version);


--
-- Name: monitors uq_monitors_org_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitors
    ADD CONSTRAINT uq_monitors_org_name UNIQUE (org_id, name);


--
-- Name: user_oidc_identities uq_oidc_identities_provider_subject; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_oidc_identities
    ADD CONSTRAINT uq_oidc_identities_provider_subject UNIQUE (provider_id, subject);


--
-- Name: user_oidc_identities uq_oidc_identities_user_provider; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_oidc_identities
    ADD CONSTRAINT uq_oidc_identities_user_provider UNIQUE (user_id, provider_id);


--
-- Name: oidc_login_flows uq_oidc_login_flows_state_hash; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_login_flows
    ADD CONSTRAINT uq_oidc_login_flows_state_hash UNIQUE (state_hash);


--
-- Name: oidc_pending_links uq_oidc_pending_links_token_hash; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_pending_links
    ADD CONSTRAINT uq_oidc_pending_links_token_hash UNIQUE (token_hash);


--
-- Name: oidc_providers uq_oidc_providers_org_slug; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_providers
    ADD CONSTRAINT uq_oidc_providers_org_slug UNIQUE (org_id, slug);


--
-- Name: org_retention_settings uq_org_retention_settings_org_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_retention_settings
    ADD CONSTRAINT uq_org_retention_settings_org_id UNIQUE (org_id);


--
-- Name: probe_agent_nonces uq_probe_agent_nonce_agent_hash; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agent_nonces
    ADD CONSTRAINT uq_probe_agent_nonce_agent_hash UNIQUE (agent_id, nonce_hash);


--
-- Name: refresh_tokens uq_refresh_tokens_jti; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refresh_tokens
    ADD CONSTRAINT uq_refresh_tokens_jti UNIQUE (jti);


--
-- Name: runbooks uq_runbooks_org_slug; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.runbooks
    ADD CONSTRAINT uq_runbooks_org_slug UNIQUE (org_id, slug);


--
-- Name: service_dependencies uq_service_dependencies_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_dependencies
    ADD CONSTRAINT uq_service_dependencies_pair UNIQUE (service_id, depends_on_service_id);


--
-- Name: service_monitors uq_service_monitors_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_monitors
    ADD CONSTRAINT uq_service_monitors_pair UNIQUE (service_id, monitor_id);


--
-- Name: services uq_services_org_slug; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.services
    ADD CONSTRAINT uq_services_org_slug UNIQUE (org_id, slug);


--
-- Name: sla_policies uq_sla_policies_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sla_policies
    ADD CONSTRAINT uq_sla_policies_pair UNIQUE (org_id, severity);


--
-- Name: slo_targets uq_slo_targets_monitor_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.slo_targets
    ADD CONSTRAINT uq_slo_targets_monitor_name UNIQUE (monitor_id, name);


--
-- Name: status_subscribers uq_status_subscribers_org_channel_endpoint; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.status_subscribers
    ADD CONSTRAINT uq_status_subscribers_org_channel_endpoint UNIQUE (org_id, channel, endpoint);


--
-- Name: user_totp_secrets uq_user_totp_secrets_user; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_totp_secrets
    ADD CONSTRAINT uq_user_totp_secrets_user UNIQUE (user_id);


--
-- Name: worker_leases uq_worker_leases_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.worker_leases
    ADD CONSTRAINT uq_worker_leases_name UNIQUE (name);


--
-- Name: user_mfa_backup_codes user_mfa_backup_codes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_mfa_backup_codes
    ADD CONSTRAINT user_mfa_backup_codes_pkey PRIMARY KEY (id);


--
-- Name: user_oidc_identities user_oidc_identities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_oidc_identities
    ADD CONSTRAINT user_oidc_identities_pkey PRIMARY KEY (id);


--
-- Name: user_totp_secrets user_totp_secrets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_totp_secrets
    ADD CONSTRAINT user_totp_secrets_pkey PRIMARY KEY (id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: webhook_deliveries webhook_deliveries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT webhook_deliveries_pkey PRIMARY KEY (id);


--
-- Name: webhook_endpoints webhook_endpoints_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT webhook_endpoints_pkey PRIMARY KEY (id);


--
-- Name: worker_leases worker_leases_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.worker_leases
    ADD CONSTRAINT worker_leases_pkey PRIMARY KEY (id);


--
-- Name: ix_action_items_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_action_items_incident_id ON public.action_items USING btree (incident_id);


--
-- Name: ix_action_items_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_action_items_org_id ON public.action_items USING btree (org_id);


--
-- Name: ix_action_items_owner_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_action_items_owner_user_id ON public.action_items USING btree (owner_user_id);


--
-- Name: ix_action_items_postmortem_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_action_items_postmortem_id ON public.action_items USING btree (postmortem_id);


--
-- Name: ix_agent_investigation_steps_investigation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_investigation_steps_investigation_id ON public.agent_investigation_steps USING btree (investigation_id);


--
-- Name: ix_agent_investigation_steps_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_investigation_steps_org_id ON public.agent_investigation_steps USING btree (org_id);


--
-- Name: ix_agent_investigations_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_investigations_incident_id ON public.agent_investigations USING btree (incident_id);


--
-- Name: ix_agent_investigations_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_investigations_org_id ON public.agent_investigations USING btree (org_id);


--
-- Name: ix_agent_investigations_org_incident; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_investigations_org_incident ON public.agent_investigations USING btree (org_id, incident_id, created_at);


--
-- Name: ix_agent_investigations_org_status_started; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_investigations_org_status_started ON public.agent_investigations USING btree (org_id, status, started_at, id);


--
-- Name: ix_agent_proposed_actions_investigation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_proposed_actions_investigation_id ON public.agent_proposed_actions USING btree (investigation_id);


--
-- Name: ix_agent_proposed_actions_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_proposed_actions_org_id ON public.agent_proposed_actions USING btree (org_id);


--
-- Name: ix_alert_channels_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_channels_org_id ON public.alert_channels USING btree (org_id);


--
-- Name: ix_alert_silences_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_silences_monitor_id ON public.alert_silences USING btree (monitor_id);


--
-- Name: ix_alert_silences_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_silences_org_id ON public.alert_silences USING btree (org_id);


--
-- Name: ix_anomaly_events_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_anomaly_events_monitor_id ON public.anomaly_events USING btree (monitor_id);


--
-- Name: ix_anomaly_events_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_anomaly_events_org_id ON public.anomaly_events USING btree (org_id);


--
-- Name: ix_anomaly_events_org_status_detected; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_anomaly_events_org_status_detected ON public.anomaly_events USING btree (org_id, status, detected_at, id);


--
-- Name: ix_anomaly_events_rule_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_anomaly_events_rule_id ON public.anomaly_events USING btree (rule_id);


--
-- Name: ix_anomaly_rules_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_anomaly_rules_monitor_id ON public.anomaly_rules USING btree (monitor_id);


--
-- Name: ix_anomaly_rules_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_anomaly_rules_org_id ON public.anomaly_rules USING btree (org_id);


--
-- Name: ix_api_keys_hashed_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_keys_hashed_key ON public.api_keys USING btree (hashed_key);


--
-- Name: ix_api_keys_key_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_keys_key_prefix ON public.api_keys USING btree (key_prefix);


--
-- Name: ix_api_keys_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_keys_org_id ON public.api_keys USING btree (org_id);


--
-- Name: ix_audit_logs_action; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_action ON public.audit_logs USING btree (action);


--
-- Name: ix_audit_logs_actor_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_actor_user_id ON public.audit_logs USING btree (actor_user_id);


--
-- Name: ix_audit_logs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_created_at ON public.audit_logs USING btree (created_at);


--
-- Name: ix_audit_logs_org_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_org_created ON public.audit_logs USING btree (org_id, created_at, id);


--
-- Name: ix_audit_logs_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_org_id ON public.audit_logs USING btree (org_id);


--
-- Name: ix_audit_logs_resource_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_resource_type ON public.audit_logs USING btree (resource_type);


--
-- Name: ix_browser_runs_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_browser_runs_monitor_id ON public.browser_runs USING btree (monitor_id);


--
-- Name: ix_browser_runs_monitor_ran; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_browser_runs_monitor_ran ON public.browser_runs USING btree (monitor_id, ran_at, id);


--
-- Name: ix_browser_runs_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_browser_runs_org_id ON public.browser_runs USING btree (org_id);


--
-- Name: ix_browser_runs_ran_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_browser_runs_ran_at ON public.browser_runs USING btree (ran_at);


--
-- Name: ix_chaos_drills_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_chaos_drills_org_id ON public.chaos_drills USING btree (org_id);


--
-- Name: ix_check_results_checked_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_check_results_checked_at ON public.check_results USING btree (checked_at);


--
-- Name: ix_check_results_monitor_checked; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_check_results_monitor_checked ON public.check_results USING btree (monitor_id, checked_at);


--
-- Name: ix_check_results_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_check_results_monitor_id ON public.check_results USING btree (monitor_id);


--
-- Name: ix_check_results_probe_agent_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_check_results_probe_agent_id ON public.check_results USING btree (probe_agent_id);


--
-- Name: ix_config_snapshots_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_config_snapshots_org_id ON public.config_snapshots USING btree (org_id);


--
-- Name: ix_custom_dashboards_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_custom_dashboards_org_id ON public.custom_dashboards USING btree (org_id);


--
-- Name: ix_custom_dashboards_share_token; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_custom_dashboards_share_token ON public.custom_dashboards USING btree (share_token);


--
-- Name: ix_deployments_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_deployments_org_id ON public.deployments USING btree (org_id);


--
-- Name: ix_escalation_policies_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_escalation_policies_org_id ON public.escalation_policies USING btree (org_id);


--
-- Name: ix_escalation_steps_alert_channel_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_escalation_steps_alert_channel_id ON public.escalation_steps USING btree (alert_channel_id);


--
-- Name: ix_escalation_steps_policy_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_escalation_steps_policy_id ON public.escalation_steps USING btree (policy_id);


--
-- Name: ix_external_dependencies_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_external_dependencies_org_id ON public.external_dependencies USING btree (org_id);


--
-- Name: ix_external_dependency_events_dep_recorded; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_external_dependency_events_dep_recorded ON public.external_dependency_events USING btree (dependency_id, recorded_at, id);


--
-- Name: ix_external_dependency_events_dependency_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_external_dependency_events_dependency_id ON public.external_dependency_events USING btree (dependency_id);


--
-- Name: ix_heartbeats_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_heartbeats_org_id ON public.heartbeats USING btree (org_id);


--
-- Name: ix_heartbeats_token; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_heartbeats_token ON public.heartbeats USING btree (token);


--
-- Name: ix_inbound_events_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_inbound_events_incident_id ON public.inbound_events USING btree (incident_id);


--
-- Name: ix_inbound_events_integration_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_inbound_events_integration_id ON public.inbound_events USING btree (integration_id);


--
-- Name: ix_inbound_events_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_inbound_events_org_id ON public.inbound_events USING btree (org_id);


--
-- Name: ix_inbound_events_org_received; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_inbound_events_org_received ON public.inbound_events USING btree (org_id, received_at, id);


--
-- Name: ix_inbound_integrations_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_inbound_integrations_org_id ON public.inbound_integrations USING btree (org_id);


--
-- Name: ix_incident_clusters_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_clusters_org_id ON public.incident_clusters USING btree (org_id);


--
-- Name: ix_incident_comment_mentions_comment_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_comment_mentions_comment_id ON public.incident_comment_mentions USING btree (comment_id);


--
-- Name: ix_incident_comment_mentions_mentioned_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_comment_mentions_mentioned_user_id ON public.incident_comment_mentions USING btree (mentioned_user_id);


--
-- Name: ix_incident_comments_incident_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_comments_incident_created ON public.incident_comments USING btree (incident_id, created_at, id);


--
-- Name: ix_incident_comments_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_comments_incident_id ON public.incident_comments USING btree (incident_id);


--
-- Name: ix_incident_comments_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_comments_org_id ON public.incident_comments USING btree (org_id);


--
-- Name: ix_incident_roles_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_roles_incident_id ON public.incident_roles USING btree (incident_id);


--
-- Name: ix_incident_roles_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_roles_user_id ON public.incident_roles USING btree (user_id);


--
-- Name: ix_incident_runbook_runs_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_runbook_runs_incident_id ON public.incident_runbook_runs USING btree (incident_id);


--
-- Name: ix_incident_runbook_runs_runbook_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_runbook_runs_runbook_id ON public.incident_runbook_runs USING btree (runbook_id);


--
-- Name: ix_incident_templates_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_templates_org_id ON public.incident_templates USING btree (org_id);


--
-- Name: ix_incident_updates_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_updates_incident_id ON public.incident_updates USING btree (incident_id);


--
-- Name: ix_incidents_fingerprint; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incidents_fingerprint ON public.incidents USING btree (fingerprint);


--
-- Name: ix_incidents_heartbeat_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incidents_heartbeat_id ON public.incidents USING btree (heartbeat_id);


--
-- Name: ix_incidents_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incidents_monitor_id ON public.incidents USING btree (monitor_id);


--
-- Name: ix_incidents_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incidents_org_id ON public.incidents USING btree (org_id);


--
-- Name: ix_maintenance_notices_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_maintenance_notices_org_id ON public.maintenance_notices USING btree (org_id);


--
-- Name: ix_maintenance_notices_window_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_maintenance_notices_window_id ON public.maintenance_notices USING btree (window_id);


--
-- Name: ix_maintenance_windows_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_maintenance_windows_monitor_id ON public.maintenance_windows USING btree (monitor_id);


--
-- Name: ix_maintenance_windows_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_maintenance_windows_org_id ON public.maintenance_windows USING btree (org_id);


--
-- Name: ix_maintenance_windows_parent_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_maintenance_windows_parent_id ON public.maintenance_windows USING btree (parent_id);


--
-- Name: ix_memberships_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_memberships_org_id ON public.memberships USING btree (org_id);


--
-- Name: ix_memberships_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_memberships_user_id ON public.memberships USING btree (user_id);


--
-- Name: ix_mfa_login_challenges_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_mfa_login_challenges_expires_at ON public.mfa_login_challenges USING btree (expires_at);


--
-- Name: ix_mfa_login_challenges_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_mfa_login_challenges_user_id ON public.mfa_login_challenges USING btree (user_id);


--
-- Name: ix_monitor_dependencies_depends_on_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitor_dependencies_depends_on_monitor_id ON public.monitor_dependencies USING btree (depends_on_monitor_id);


--
-- Name: ix_monitor_dependencies_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitor_dependencies_monitor_id ON public.monitor_dependencies USING btree (monitor_id);


--
-- Name: ix_monitor_dependencies_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitor_dependencies_org_id ON public.monitor_dependencies USING btree (org_id);


--
-- Name: ix_monitor_groups_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitor_groups_org_id ON public.monitor_groups USING btree (org_id);


--
-- Name: ix_monitor_revisions_monitor_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitor_revisions_monitor_created ON public.monitor_revisions USING btree (monitor_id, created_at, id);


--
-- Name: ix_monitor_revisions_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitor_revisions_org_id ON public.monitor_revisions USING btree (org_id);


--
-- Name: ix_monitors_claim_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitors_claim_expires_at ON public.monitors USING btree (claim_expires_at);


--
-- Name: ix_monitors_escalation_policy_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitors_escalation_policy_id ON public.monitors USING btree (escalation_policy_id);


--
-- Name: ix_monitors_group_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitors_group_id ON public.monitors USING btree (group_id);


--
-- Name: ix_monitors_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitors_org_id ON public.monitors USING btree (org_id);


--
-- Name: ix_monitors_probe_agent_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_monitors_probe_agent_id ON public.monitors USING btree (probe_agent_id);


--
-- Name: ix_notification_deliveries_channel_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notification_deliveries_channel_id ON public.notification_deliveries USING btree (channel_id);


--
-- Name: ix_notification_deliveries_event_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notification_deliveries_event_type ON public.notification_deliveries USING btree (event_type);


--
-- Name: ix_notification_deliveries_group_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notification_deliveries_group_id ON public.notification_deliveries USING btree (group_id);


--
-- Name: ix_notification_deliveries_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notification_deliveries_incident_id ON public.notification_deliveries USING btree (incident_id);


--
-- Name: ix_notification_deliveries_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notification_deliveries_org_id ON public.notification_deliveries USING btree (org_id);


--
-- Name: ix_notification_deliveries_org_status_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notification_deliveries_org_status_created ON public.notification_deliveries USING btree (org_id, status, created_at, id);


--
-- Name: ix_oidc_login_flows_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oidc_login_flows_expires_at ON public.oidc_login_flows USING btree (expires_at);


--
-- Name: ix_oidc_login_flows_provider_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oidc_login_flows_provider_id ON public.oidc_login_flows USING btree (provider_id);


--
-- Name: ix_oidc_pending_links_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oidc_pending_links_expires_at ON public.oidc_pending_links USING btree (expires_at);


--
-- Name: ix_oidc_pending_links_provider_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oidc_pending_links_provider_id ON public.oidc_pending_links USING btree (provider_id);


--
-- Name: ix_oidc_providers_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oidc_providers_org_id ON public.oidc_providers USING btree (org_id);


--
-- Name: ix_oidc_providers_slug; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oidc_providers_slug ON public.oidc_providers USING btree (slug);


--
-- Name: ix_oncall_overrides_schedule_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oncall_overrides_schedule_id ON public.oncall_overrides USING btree (schedule_id);


--
-- Name: ix_oncall_overrides_starts_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oncall_overrides_starts_at ON public.oncall_overrides USING btree (starts_at);


--
-- Name: ix_oncall_schedules_calendar_token; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oncall_schedules_calendar_token ON public.oncall_schedules USING btree (calendar_token);


--
-- Name: ix_oncall_schedules_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_oncall_schedules_org_id ON public.oncall_schedules USING btree (org_id);


--
-- Name: ix_org_billing_grace_until; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_org_billing_grace_until ON public.org_billing USING btree (grace_until);


--
-- Name: ix_org_billing_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_org_billing_org_id ON public.org_billing USING btree (org_id);


--
-- Name: ix_org_billing_stripe_customer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_org_billing_stripe_customer_id ON public.org_billing USING btree (stripe_customer_id);


--
-- Name: ix_org_billing_stripe_subscription_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_org_billing_stripe_subscription_id ON public.org_billing USING btree (stripe_subscription_id);


--
-- Name: ix_org_invites_email; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_org_invites_email ON public.org_invites USING btree (email);


--
-- Name: ix_org_invites_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_org_invites_org_id ON public.org_invites USING btree (org_id);


--
-- Name: ix_org_invites_token; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_org_invites_token ON public.org_invites USING btree (token);


--
-- Name: ix_organizations_slug; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_organizations_slug ON public.organizations USING btree (slug);


--
-- Name: ix_postmortems_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_postmortems_org_id ON public.postmortems USING btree (org_id);


--
-- Name: ix_probe_agent_nonces_agent_expires; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_probe_agent_nonces_agent_expires ON public.probe_agent_nonces USING btree (agent_id, expires_at);


--
-- Name: ix_probe_agent_nonces_agent_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_probe_agent_nonces_agent_id ON public.probe_agent_nonces USING btree (agent_id);


--
-- Name: ix_probe_agents_enrollment_token_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_probe_agents_enrollment_token_hash ON public.probe_agents USING btree (enrollment_token_hash);


--
-- Name: ix_probe_agents_hashed_token; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_probe_agents_hashed_token ON public.probe_agents USING btree (hashed_token);


--
-- Name: ix_probe_agents_key_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_probe_agents_key_id ON public.probe_agents USING btree (key_id);


--
-- Name: ix_probe_agents_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_probe_agents_org_id ON public.probe_agents USING btree (org_id);


--
-- Name: ix_probe_agents_token_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_probe_agents_token_prefix ON public.probe_agents USING btree (token_prefix);


--
-- Name: ix_push_subscriptions_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_push_subscriptions_org_id ON public.push_subscriptions USING btree (org_id);


--
-- Name: ix_push_subscriptions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_push_subscriptions_user_id ON public.push_subscriptions USING btree (user_id);


--
-- Name: ix_refresh_tokens_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_refresh_tokens_expires_at ON public.refresh_tokens USING btree (expires_at);


--
-- Name: ix_refresh_tokens_family_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_refresh_tokens_family_id ON public.refresh_tokens USING btree (family_id);


--
-- Name: ix_refresh_tokens_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_refresh_tokens_user_id ON public.refresh_tokens USING btree (user_id);


--
-- Name: ix_remediation_actions_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_remediation_actions_monitor_id ON public.remediation_actions USING btree (monitor_id);


--
-- Name: ix_remediation_actions_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_remediation_actions_org_id ON public.remediation_actions USING btree (org_id);


--
-- Name: ix_remediation_runs_action_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_remediation_runs_action_id ON public.remediation_runs USING btree (action_id);


--
-- Name: ix_remediation_runs_action_status_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_remediation_runs_action_status_created ON public.remediation_runs USING btree (action_id, status, created_at, id);


--
-- Name: ix_remediation_runs_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_remediation_runs_incident_id ON public.remediation_runs USING btree (incident_id);


--
-- Name: ix_report_runs_report_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_runs_report_created ON public.report_runs USING btree (report_id, created_at, id);


--
-- Name: ix_report_runs_report_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_runs_report_id ON public.report_runs USING btree (report_id);


--
-- Name: ix_routing_rules_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_routing_rules_org_id ON public.routing_rules USING btree (org_id);


--
-- Name: ix_runbooks_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_runbooks_org_id ON public.runbooks USING btree (org_id);


--
-- Name: ix_runbooks_trigger_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_runbooks_trigger_monitor_id ON public.runbooks USING btree (trigger_monitor_id);


--
-- Name: ix_saved_searches_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_saved_searches_org_id ON public.saved_searches USING btree (org_id);


--
-- Name: ix_saved_searches_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_saved_searches_user_id ON public.saved_searches USING btree (user_id);


--
-- Name: ix_scheduled_reports_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheduled_reports_org_id ON public.scheduled_reports USING btree (org_id);


--
-- Name: ix_service_cost_profiles_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_cost_profiles_org_id ON public.service_cost_profiles USING btree (org_id);


--
-- Name: ix_service_dependencies_depends_on_service_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_dependencies_depends_on_service_id ON public.service_dependencies USING btree (depends_on_service_id);


--
-- Name: ix_service_dependencies_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_dependencies_org_id ON public.service_dependencies USING btree (org_id);


--
-- Name: ix_service_dependencies_service_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_dependencies_service_id ON public.service_dependencies USING btree (service_id);


--
-- Name: ix_service_monitors_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_monitors_monitor_id ON public.service_monitors USING btree (monitor_id);


--
-- Name: ix_service_monitors_service_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_monitors_service_id ON public.service_monitors USING btree (service_id);


--
-- Name: ix_services_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_services_org_id ON public.services USING btree (org_id);


--
-- Name: ix_sla_policies_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_sla_policies_org_id ON public.sla_policies USING btree (org_id);


--
-- Name: ix_slo_targets_monitor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_slo_targets_monitor_id ON public.slo_targets USING btree (monitor_id);


--
-- Name: ix_slo_targets_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_slo_targets_org_id ON public.slo_targets USING btree (org_id);


--
-- Name: ix_status_subscribers_confirm_token; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_status_subscribers_confirm_token ON public.status_subscribers USING btree (confirm_token);


--
-- Name: ix_status_subscribers_endpoint; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_status_subscribers_endpoint ON public.status_subscribers USING btree (endpoint);


--
-- Name: ix_status_subscribers_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_status_subscribers_org_id ON public.status_subscribers USING btree (org_id);


--
-- Name: ix_stripe_webhook_events_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_stripe_webhook_events_org_id ON public.stripe_webhook_events USING btree (org_id);


--
-- Name: ix_stripe_webhook_events_stripe_event_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_stripe_webhook_events_stripe_event_id ON public.stripe_webhook_events USING btree (stripe_event_id);


--
-- Name: ix_subscriber_notifications_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_subscriber_notifications_incident_id ON public.subscriber_notifications USING btree (incident_id);


--
-- Name: ix_subscriber_notifications_status_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_subscriber_notifications_status_created ON public.subscriber_notifications USING btree (status, created_at, id);


--
-- Name: ix_subscriber_notifications_subscriber_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_subscriber_notifications_subscriber_id ON public.subscriber_notifications USING btree (subscriber_id);


--
-- Name: ix_synthetic_runs_workflow_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_synthetic_runs_workflow_id ON public.synthetic_runs USING btree (workflow_id);


--
-- Name: ix_synthetic_runs_workflow_ran; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_synthetic_runs_workflow_ran ON public.synthetic_runs USING btree (workflow_id, ran_at, id);


--
-- Name: ix_synthetic_workflows_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_synthetic_workflows_org_id ON public.synthetic_workflows USING btree (org_id);


--
-- Name: ix_tracked_certificates_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_tracked_certificates_org_id ON public.tracked_certificates USING btree (org_id);


--
-- Name: ix_user_mfa_backup_codes_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_mfa_backup_codes_user_id ON public.user_mfa_backup_codes USING btree (user_id);


--
-- Name: ix_user_oidc_identities_provider_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_oidc_identities_provider_id ON public.user_oidc_identities USING btree (provider_id);


--
-- Name: ix_user_oidc_identities_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_oidc_identities_user_id ON public.user_oidc_identities USING btree (user_id);


--
-- Name: ix_user_totp_secrets_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_totp_secrets_user_id ON public.user_totp_secrets USING btree (user_id);


--
-- Name: ix_users_email; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);


--
-- Name: ix_webhook_deliveries_endpoint_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_deliveries_endpoint_id ON public.webhook_deliveries USING btree (endpoint_id);


--
-- Name: ix_webhook_deliveries_event_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_deliveries_event_type ON public.webhook_deliveries USING btree (event_type);


--
-- Name: ix_webhook_deliveries_group_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_deliveries_group_id ON public.webhook_deliveries USING btree (group_id);


--
-- Name: ix_webhook_deliveries_status_delivered_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_deliveries_status_delivered_at ON public.webhook_deliveries USING btree (status, delivered_at, id);


--
-- Name: ix_webhook_deliveries_status_retry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_deliveries_status_retry ON public.webhook_deliveries USING btree (status, next_attempt_at);


--
-- Name: ix_webhook_endpoints_org_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_endpoints_org_id ON public.webhook_endpoints USING btree (org_id);


--
-- Name: ix_worker_leases_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_worker_leases_expires_at ON public.worker_leases USING btree (expires_at);


--
-- Name: uq_maintenance_occurrence_parent_start; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_maintenance_occurrence_parent_start ON public.maintenance_windows USING btree (parent_id, starts_at);


--
-- Name: uq_org_invite_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_org_invite_pending ON public.org_invites USING btree (org_id, lower((email)::text)) WHERE ((accepted_at IS NULL) AND (superseded_at IS NULL));


--
-- Name: uq_remediation_runs_one_pending_per_action; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_remediation_runs_one_pending_per_action ON public.remediation_runs USING btree (action_id) WHERE ((status)::text = 'pending'::text);


--
-- Name: action_items action_items_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_items
    ADD CONSTRAINT action_items_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE SET NULL;


--
-- Name: action_items action_items_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_items
    ADD CONSTRAINT action_items_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: action_items action_items_owner_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_items
    ADD CONSTRAINT action_items_owner_user_id_fkey FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: action_items action_items_postmortem_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_items
    ADD CONSTRAINT action_items_postmortem_id_fkey FOREIGN KEY (postmortem_id) REFERENCES public.postmortems(id) ON DELETE SET NULL;


--
-- Name: agent_investigation_steps agent_investigation_steps_investigation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigation_steps
    ADD CONSTRAINT agent_investigation_steps_investigation_id_fkey FOREIGN KEY (investigation_id) REFERENCES public.agent_investigations(id) ON DELETE CASCADE;


--
-- Name: agent_investigation_steps agent_investigation_steps_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigation_steps
    ADD CONSTRAINT agent_investigation_steps_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: agent_investigations agent_investigations_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigations
    ADD CONSTRAINT agent_investigations_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE CASCADE;


--
-- Name: agent_investigations agent_investigations_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigations
    ADD CONSTRAINT agent_investigations_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: agent_investigations agent_investigations_triggered_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_investigations
    ADD CONSTRAINT agent_investigations_triggered_by_user_id_fkey FOREIGN KEY (triggered_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: agent_proposed_actions agent_proposed_actions_decided_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_proposed_actions
    ADD CONSTRAINT agent_proposed_actions_decided_by_user_id_fkey FOREIGN KEY (decided_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: agent_proposed_actions agent_proposed_actions_investigation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_proposed_actions
    ADD CONSTRAINT agent_proposed_actions_investigation_id_fkey FOREIGN KEY (investigation_id) REFERENCES public.agent_investigations(id) ON DELETE CASCADE;


--
-- Name: agent_proposed_actions agent_proposed_actions_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_proposed_actions
    ADD CONSTRAINT agent_proposed_actions_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: alert_channels alert_channels_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_channels
    ADD CONSTRAINT alert_channels_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: alert_silences alert_silences_created_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_silences
    ADD CONSTRAINT alert_silences_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: alert_silences alert_silences_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_silences
    ADD CONSTRAINT alert_silences_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: alert_silences alert_silences_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_silences
    ADD CONSTRAINT alert_silences_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: anomaly_events anomaly_events_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_events
    ADD CONSTRAINT anomaly_events_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: anomaly_events anomaly_events_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_events
    ADD CONSTRAINT anomaly_events_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: anomaly_events anomaly_events_rule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_events
    ADD CONSTRAINT anomaly_events_rule_id_fkey FOREIGN KEY (rule_id) REFERENCES public.anomaly_rules(id) ON DELETE CASCADE;


--
-- Name: anomaly_rules anomaly_rules_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_rules
    ADD CONSTRAINT anomaly_rules_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: anomaly_rules anomaly_rules_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_rules
    ADD CONSTRAINT anomaly_rules_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: api_keys api_keys_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: audit_logs audit_logs_actor_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_actor_user_id_fkey FOREIGN KEY (actor_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: audit_logs audit_logs_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: browser_runs browser_runs_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.browser_runs
    ADD CONSTRAINT browser_runs_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: browser_runs browser_runs_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.browser_runs
    ADD CONSTRAINT browser_runs_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: chaos_drills chaos_drills_created_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chaos_drills
    ADD CONSTRAINT chaos_drills_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: chaos_drills chaos_drills_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chaos_drills
    ADD CONSTRAINT chaos_drills_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: chaos_drills chaos_drills_service_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chaos_drills
    ADD CONSTRAINT chaos_drills_service_id_fkey FOREIGN KEY (service_id) REFERENCES public.services(id) ON DELETE SET NULL;


--
-- Name: check_results check_results_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.check_results
    ADD CONSTRAINT check_results_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: config_snapshots config_snapshots_created_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_snapshots
    ADD CONSTRAINT config_snapshots_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: config_snapshots config_snapshots_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_snapshots
    ADD CONSTRAINT config_snapshots_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: custom_dashboards custom_dashboards_created_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_dashboards
    ADD CONSTRAINT custom_dashboards_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: custom_dashboards custom_dashboards_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_dashboards
    ADD CONSTRAINT custom_dashboards_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: deployments deployments_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments
    ADD CONSTRAINT deployments_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: deployments deployments_service_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.deployments
    ADD CONSTRAINT deployments_service_id_fkey FOREIGN KEY (service_id) REFERENCES public.services(id) ON DELETE SET NULL;


--
-- Name: escalation_policies escalation_policies_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escalation_policies
    ADD CONSTRAINT escalation_policies_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: escalation_steps escalation_steps_alert_channel_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escalation_steps
    ADD CONSTRAINT escalation_steps_alert_channel_id_fkey FOREIGN KEY (alert_channel_id) REFERENCES public.alert_channels(id) ON DELETE CASCADE;


--
-- Name: escalation_steps escalation_steps_policy_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.escalation_steps
    ADD CONSTRAINT escalation_steps_policy_id_fkey FOREIGN KEY (policy_id) REFERENCES public.escalation_policies(id) ON DELETE CASCADE;


--
-- Name: external_dependencies external_dependencies_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_dependencies
    ADD CONSTRAINT external_dependencies_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: external_dependency_events external_dependency_events_dependency_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_dependency_events
    ADD CONSTRAINT external_dependency_events_dependency_id_fkey FOREIGN KEY (dependency_id) REFERENCES public.external_dependencies(id) ON DELETE CASCADE;


--
-- Name: check_results fk_check_results_probe_agent_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.check_results
    ADD CONSTRAINT fk_check_results_probe_agent_id FOREIGN KEY (probe_agent_id) REFERENCES public.probe_agents(id) ON DELETE SET NULL;


--
-- Name: incidents fk_incidents_acknowledged_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incidents
    ADD CONSTRAINT fk_incidents_acknowledged_by FOREIGN KEY (acknowledged_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: incidents fk_incidents_heartbeat_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incidents
    ADD CONSTRAINT fk_incidents_heartbeat_id FOREIGN KEY (heartbeat_id) REFERENCES public.heartbeats(id) ON DELETE CASCADE;


--
-- Name: maintenance_windows fk_maintenance_windows_parent_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_windows
    ADD CONSTRAINT fk_maintenance_windows_parent_id FOREIGN KEY (parent_id) REFERENCES public.maintenance_windows(id) ON DELETE CASCADE;


--
-- Name: monitors fk_monitors_escalation_policy_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitors
    ADD CONSTRAINT fk_monitors_escalation_policy_id FOREIGN KEY (escalation_policy_id) REFERENCES public.escalation_policies(id) ON DELETE SET NULL;


--
-- Name: monitors fk_monitors_group_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitors
    ADD CONSTRAINT fk_monitors_group_id FOREIGN KEY (group_id) REFERENCES public.monitor_groups(id) ON DELETE SET NULL;


--
-- Name: monitors fk_monitors_probe_agent_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitors
    ADD CONSTRAINT fk_monitors_probe_agent_id FOREIGN KEY (probe_agent_id) REFERENCES public.probe_agents(id) ON DELETE SET NULL;


--
-- Name: heartbeats heartbeats_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.heartbeats
    ADD CONSTRAINT heartbeats_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: inbound_events inbound_events_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_events
    ADD CONSTRAINT inbound_events_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE SET NULL;


--
-- Name: inbound_events inbound_events_integration_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_events
    ADD CONSTRAINT inbound_events_integration_id_fkey FOREIGN KEY (integration_id) REFERENCES public.inbound_integrations(id) ON DELETE CASCADE;


--
-- Name: inbound_events inbound_events_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_events
    ADD CONSTRAINT inbound_events_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: inbound_integrations inbound_integrations_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inbound_integrations
    ADD CONSTRAINT inbound_integrations_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: incident_clusters incident_clusters_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_clusters
    ADD CONSTRAINT incident_clusters_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: incident_comment_mentions incident_comment_mentions_comment_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comment_mentions
    ADD CONSTRAINT incident_comment_mentions_comment_id_fkey FOREIGN KEY (comment_id) REFERENCES public.incident_comments(id) ON DELETE CASCADE;


--
-- Name: incident_comment_mentions incident_comment_mentions_mentioned_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comment_mentions
    ADD CONSTRAINT incident_comment_mentions_mentioned_user_id_fkey FOREIGN KEY (mentioned_user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: incident_comment_mentions incident_comment_mentions_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comment_mentions
    ADD CONSTRAINT incident_comment_mentions_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: incident_comments incident_comments_author_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comments
    ADD CONSTRAINT incident_comments_author_id_fkey FOREIGN KEY (author_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: incident_comments incident_comments_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comments
    ADD CONSTRAINT incident_comments_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE CASCADE;


--
-- Name: incident_comments incident_comments_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_comments
    ADD CONSTRAINT incident_comments_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: incident_roles incident_roles_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_roles
    ADD CONSTRAINT incident_roles_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE CASCADE;


--
-- Name: incident_roles incident_roles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_roles
    ADD CONSTRAINT incident_roles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: incident_runbook_runs incident_runbook_runs_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_runbook_runs
    ADD CONSTRAINT incident_runbook_runs_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE CASCADE;


--
-- Name: incident_runbook_runs incident_runbook_runs_runbook_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_runbook_runs
    ADD CONSTRAINT incident_runbook_runs_runbook_id_fkey FOREIGN KEY (runbook_id) REFERENCES public.runbooks(id) ON DELETE CASCADE;


--
-- Name: incident_templates incident_templates_created_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_templates
    ADD CONSTRAINT incident_templates_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: incident_templates incident_templates_default_runbook_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_templates
    ADD CONSTRAINT incident_templates_default_runbook_id_fkey FOREIGN KEY (default_runbook_id) REFERENCES public.runbooks(id) ON DELETE SET NULL;


--
-- Name: incident_templates incident_templates_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_templates
    ADD CONSTRAINT incident_templates_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: incident_updates incident_updates_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_updates
    ADD CONSTRAINT incident_updates_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE CASCADE;


--
-- Name: incidents incidents_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incidents
    ADD CONSTRAINT incidents_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: incidents incidents_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incidents
    ADD CONSTRAINT incidents_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: maintenance_notices maintenance_notices_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_notices
    ADD CONSTRAINT maintenance_notices_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: maintenance_notices maintenance_notices_window_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_notices
    ADD CONSTRAINT maintenance_notices_window_id_fkey FOREIGN KEY (window_id) REFERENCES public.maintenance_windows(id) ON DELETE CASCADE;


--
-- Name: maintenance_windows maintenance_windows_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_windows
    ADD CONSTRAINT maintenance_windows_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: maintenance_windows maintenance_windows_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_windows
    ADD CONSTRAINT maintenance_windows_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: maintenance_windows maintenance_windows_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.maintenance_windows
    ADD CONSTRAINT maintenance_windows_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: memberships memberships_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memberships
    ADD CONSTRAINT memberships_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: memberships memberships_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memberships
    ADD CONSTRAINT memberships_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: mfa_login_challenges mfa_login_challenges_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mfa_login_challenges
    ADD CONSTRAINT mfa_login_challenges_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: monitor_dependencies monitor_dependencies_depends_on_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_dependencies
    ADD CONSTRAINT monitor_dependencies_depends_on_monitor_id_fkey FOREIGN KEY (depends_on_monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: monitor_dependencies monitor_dependencies_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_dependencies
    ADD CONSTRAINT monitor_dependencies_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: monitor_dependencies monitor_dependencies_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_dependencies
    ADD CONSTRAINT monitor_dependencies_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: monitor_groups monitor_groups_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_groups
    ADD CONSTRAINT monitor_groups_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: monitor_revisions monitor_revisions_changed_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_revisions
    ADD CONSTRAINT monitor_revisions_changed_by_id_fkey FOREIGN KEY (changed_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: monitor_revisions monitor_revisions_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_revisions
    ADD CONSTRAINT monitor_revisions_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: monitor_revisions monitor_revisions_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitor_revisions
    ADD CONSTRAINT monitor_revisions_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: monitors monitors_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitors
    ADD CONSTRAINT monitors_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: notification_deliveries notification_deliveries_channel_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_channel_id_fkey FOREIGN KEY (channel_id) REFERENCES public.alert_channels(id) ON DELETE SET NULL;


--
-- Name: notification_deliveries notification_deliveries_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE SET NULL;


--
-- Name: notification_deliveries notification_deliveries_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: oidc_login_flows oidc_login_flows_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_login_flows
    ADD CONSTRAINT oidc_login_flows_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.oidc_providers(id) ON DELETE CASCADE;


--
-- Name: oidc_pending_links oidc_pending_links_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_pending_links
    ADD CONSTRAINT oidc_pending_links_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.oidc_providers(id) ON DELETE CASCADE;


--
-- Name: oidc_providers oidc_providers_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oidc_providers
    ADD CONSTRAINT oidc_providers_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: oncall_overrides oncall_overrides_schedule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oncall_overrides
    ADD CONSTRAINT oncall_overrides_schedule_id_fkey FOREIGN KEY (schedule_id) REFERENCES public.oncall_schedules(id) ON DELETE CASCADE;


--
-- Name: oncall_schedules oncall_schedules_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.oncall_schedules
    ADD CONSTRAINT oncall_schedules_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: org_billing org_billing_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_billing
    ADD CONSTRAINT org_billing_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: org_invites org_invites_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_invites
    ADD CONSTRAINT org_invites_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: org_quotas org_quotas_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_quotas
    ADD CONSTRAINT org_quotas_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: org_retention_settings org_retention_settings_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.org_retention_settings
    ADD CONSTRAINT org_retention_settings_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: postmortems postmortems_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.postmortems
    ADD CONSTRAINT postmortems_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE CASCADE;


--
-- Name: postmortems postmortems_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.postmortems
    ADD CONSTRAINT postmortems_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: probe_agent_nonces probe_agent_nonces_agent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agent_nonces
    ADD CONSTRAINT probe_agent_nonces_agent_id_fkey FOREIGN KEY (agent_id) REFERENCES public.probe_agents(id) ON DELETE CASCADE;


--
-- Name: probe_agents probe_agents_created_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agents
    ADD CONSTRAINT probe_agents_created_by_user_id_fkey FOREIGN KEY (created_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: probe_agents probe_agents_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.probe_agents
    ADD CONSTRAINT probe_agents_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: push_subscriptions push_subscriptions_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.push_subscriptions
    ADD CONSTRAINT push_subscriptions_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: push_subscriptions push_subscriptions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.push_subscriptions
    ADD CONSTRAINT push_subscriptions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: refresh_tokens refresh_tokens_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refresh_tokens
    ADD CONSTRAINT refresh_tokens_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: remediation_actions remediation_actions_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_actions
    ADD CONSTRAINT remediation_actions_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: remediation_actions remediation_actions_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_actions
    ADD CONSTRAINT remediation_actions_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: remediation_runs remediation_runs_action_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_runs
    ADD CONSTRAINT remediation_runs_action_id_fkey FOREIGN KEY (action_id) REFERENCES public.remediation_actions(id) ON DELETE CASCADE;


--
-- Name: remediation_runs remediation_runs_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.remediation_runs
    ADD CONSTRAINT remediation_runs_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE SET NULL;


--
-- Name: report_runs report_runs_report_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_runs
    ADD CONSTRAINT report_runs_report_id_fkey FOREIGN KEY (report_id) REFERENCES public.scheduled_reports(id) ON DELETE CASCADE;


--
-- Name: routing_rules routing_rules_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.routing_rules
    ADD CONSTRAINT routing_rules_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: runbooks runbooks_created_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.runbooks
    ADD CONSTRAINT runbooks_created_by_id_fkey FOREIGN KEY (created_by_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: runbooks runbooks_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.runbooks
    ADD CONSTRAINT runbooks_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: runbooks runbooks_trigger_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.runbooks
    ADD CONSTRAINT runbooks_trigger_monitor_id_fkey FOREIGN KEY (trigger_monitor_id) REFERENCES public.monitors(id) ON DELETE SET NULL;


--
-- Name: saved_searches saved_searches_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_searches
    ADD CONSTRAINT saved_searches_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: saved_searches saved_searches_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_searches
    ADD CONSTRAINT saved_searches_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: scheduled_reports scheduled_reports_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_reports
    ADD CONSTRAINT scheduled_reports_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: service_cost_profiles service_cost_profiles_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_cost_profiles
    ADD CONSTRAINT service_cost_profiles_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: service_cost_profiles service_cost_profiles_service_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_cost_profiles
    ADD CONSTRAINT service_cost_profiles_service_id_fkey FOREIGN KEY (service_id) REFERENCES public.services(id) ON DELETE CASCADE;


--
-- Name: service_dependencies service_dependencies_depends_on_service_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_dependencies
    ADD CONSTRAINT service_dependencies_depends_on_service_id_fkey FOREIGN KEY (depends_on_service_id) REFERENCES public.services(id) ON DELETE CASCADE;


--
-- Name: service_dependencies service_dependencies_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_dependencies
    ADD CONSTRAINT service_dependencies_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: service_dependencies service_dependencies_service_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_dependencies
    ADD CONSTRAINT service_dependencies_service_id_fkey FOREIGN KEY (service_id) REFERENCES public.services(id) ON DELETE CASCADE;


--
-- Name: service_monitors service_monitors_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_monitors
    ADD CONSTRAINT service_monitors_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: service_monitors service_monitors_service_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_monitors
    ADD CONSTRAINT service_monitors_service_id_fkey FOREIGN KEY (service_id) REFERENCES public.services(id) ON DELETE CASCADE;


--
-- Name: services services_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.services
    ADD CONSTRAINT services_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: sla_policies sla_policies_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sla_policies
    ADD CONSTRAINT sla_policies_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: slo_targets slo_targets_monitor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.slo_targets
    ADD CONSTRAINT slo_targets_monitor_id_fkey FOREIGN KEY (monitor_id) REFERENCES public.monitors(id) ON DELETE CASCADE;


--
-- Name: slo_targets slo_targets_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.slo_targets
    ADD CONSTRAINT slo_targets_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: status_subscribers status_subscribers_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.status_subscribers
    ADD CONSTRAINT status_subscribers_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: stripe_webhook_events stripe_webhook_events_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stripe_webhook_events
    ADD CONSTRAINT stripe_webhook_events_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: subscriber_notifications subscriber_notifications_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriber_notifications
    ADD CONSTRAINT subscriber_notifications_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incidents(id) ON DELETE CASCADE;


--
-- Name: subscriber_notifications subscriber_notifications_subscriber_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriber_notifications
    ADD CONSTRAINT subscriber_notifications_subscriber_id_fkey FOREIGN KEY (subscriber_id) REFERENCES public.status_subscribers(id) ON DELETE CASCADE;


--
-- Name: synthetic_runs synthetic_runs_workflow_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.synthetic_runs
    ADD CONSTRAINT synthetic_runs_workflow_id_fkey FOREIGN KEY (workflow_id) REFERENCES public.synthetic_workflows(id) ON DELETE CASCADE;


--
-- Name: synthetic_workflows synthetic_workflows_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.synthetic_workflows
    ADD CONSTRAINT synthetic_workflows_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: tracked_certificates tracked_certificates_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tracked_certificates
    ADD CONSTRAINT tracked_certificates_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: user_mfa_backup_codes user_mfa_backup_codes_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_mfa_backup_codes
    ADD CONSTRAINT user_mfa_backup_codes_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_oidc_identities user_oidc_identities_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_oidc_identities
    ADD CONSTRAINT user_oidc_identities_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.oidc_providers(id) ON DELETE CASCADE;


--
-- Name: user_oidc_identities user_oidc_identities_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_oidc_identities
    ADD CONSTRAINT user_oidc_identities_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_totp_secrets user_totp_secrets_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_totp_secrets
    ADD CONSTRAINT user_totp_secrets_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: webhook_deliveries webhook_deliveries_endpoint_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT webhook_deliveries_endpoint_id_fkey FOREIGN KEY (endpoint_id) REFERENCES public.webhook_endpoints(id) ON DELETE CASCADE;


--
-- Name: webhook_endpoints webhook_endpoints_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT webhook_endpoints_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--


