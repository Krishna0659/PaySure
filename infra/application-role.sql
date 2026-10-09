-- Execute as the migration owner after migrations. Configure an externally managed
-- login as a member of paysure_app; never run the API as owner or superuser.
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='paysure_app') THEN CREATE ROLE paysure_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE; END IF; END $$;
GRANT USAGE ON SCHEMA public TO paysure_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO paysure_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO paysure_app;
REVOKE UPDATE, DELETE, TRUNCATE ON journal_accounts, journal_operations, journal_postings, legacy_money_quarantine FROM paysure_app;
REVOKE INSERT ON legacy_money_quarantine FROM paysure_app;
REVOKE ALL ON alembic_version FROM paysure_app;
GRANT SELECT ON alembic_version TO paysure_app;
-- Do not grant CREATE on the schema, ownership, TRIGGER, or replication privileges.
REVOKE UPDATE, DELETE, TRUNCATE ON project_events, settlement_decisions FROM paysure_app;

REVOKE UPDATE, DELETE, TRUNCATE ON commercial_terms, security_events FROM paysure_app;

REVOKE UPDATE, DELETE, TRUNCATE ON email_events FROM paysure_app;
