-- DDL for var/platform.db (SPEC section 6). Times are ISO 8601 UTC text from the clock client.
-- Every listing orders by created_at, id.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS firms (
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  cms_type TEXT NOT NULL,                              -- registry name of the CMS adapter
  cms_config TEXT NOT NULL DEFAULT '{}',               -- JSON: env variable names only
  config TEXT NOT NULL,                                -- JSON: FirmConfig
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS providers (
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  email TEXT, fax TEXT, phone TEXT, portal_url TEXT,
  preferred_channel TEXT NOT NULL CHECK (preferred_channel IN ('email', 'fax', 'portal')),
  required_form TEXT CHECK (required_form IS NULL OR required_form GLOB '[A-Z0-9-]*'),
  fee_policy TEXT NOT NULL DEFAULT '{}', payment_ref TEXT, portal_map TEXT,
  cms_refs TEXT NOT NULL DEFAULT '{}',                 -- JSON: {firm_id: that firm's CMS provider value}
  notes TEXT NOT NULL DEFAULT '[]',                    -- JSON: [ProviderNote]
  updated_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS clients (
  id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id),
  cms_client_id TEXT NOT NULL, name TEXT NOT NULL, dob TEXT NOT NULL,
  email TEXT, phone TEXT, address TEXT, cms_version TEXT NOT NULL, synced_at TEXT NOT NULL,
  UNIQUE (firm_id, cms_client_id));

CREATE TABLE IF NOT EXISTS cases (
  id TEXT PRIMARY KEY, firm_id TEXT NOT NULL REFERENCES firms(id), client_id TEXT NOT NULL REFERENCES clients(id),
  cms_matter_id TEXT NOT NULL, injury_date TEXT,
  hipaa_doc_ref TEXT, hipaa_signed_at TEXT, hipaa_expires_at TEXT,
  cms_version TEXT NOT NULL, synced_at TEXT NOT NULL,
  UNIQUE (firm_id, cms_matter_id));

CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY,
  firm_id TEXT NOT NULL REFERENCES firms(id),
  case_id TEXT NOT NULL REFERENCES cases(id),
  provider_id TEXT REFERENCES providers(id),           -- NULL when the playbook has no provider counterparty
  cms_task_id TEXT,                                     -- NULL for a platform-created task
  playbook_id TEXT NOT NULL, playbook_version INTEGER NOT NULL,
  reference_code TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL CHECK (status IN ('new', 'active', 'awaiting_firm', 'submitted', 'cancelled')),
  inputs TEXT NOT NULL DEFAULT '{}',                   -- JSON: the playbook's Inputs model
  cms_version TEXT, synced_at TEXT,
  progress TEXT NOT NULL DEFAULT '{}',                 -- JSON: the playbook's Progress model
  outcome TEXT,                                         -- JSON: the playbook's Outcome model
  next_wake_at TEXT, wake_reason TEXT,
  retry_at TEXT, failure_count INTEGER NOT NULL DEFAULT 0,
  pause_event_id TEXT,                                  -- the thread_posted event of the current pause
  deadline_at TEXT,                                     -- NULL = no cap
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS tasks_by_cms ON tasks (firm_id, cms_task_id) WHERE cms_task_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS tasks_due ON tasks (next_wake_at) WHERE next_wake_at IS NOT NULL;

CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,                                  -- evt_ + uuid7, so ids sort by time
  task_id TEXT REFERENCES tasks(id),                    -- NULL until matched
  firm_id TEXT NOT NULL REFERENCES firms(id),
  type TEXT NOT NULL,
  direction TEXT NOT NULL CHECK (direction IN ('in', 'out', 'internal')),
  payload TEXT NOT NULL DEFAULT '{}',
  dedupe_key TEXT UNIQUE,
  status TEXT NOT NULL CHECK (status IN ('pending', 'done', 'unmatched')),
  created_at TEXT NOT NULL, processed_at TEXT);
CREATE INDEX IF NOT EXISTS events_by_task ON events (task_id, status, created_at, id);
