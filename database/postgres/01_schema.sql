-- =====================================================================
-- AI Resume Analyzer & ATS Optimizer - PostgreSQL schema (Supabase)
-- Generated from backend/app/models by backend/scripts/export_schema.py.
--
-- Run in the Supabase SQL editor, with psql, or with:
--     python backend/scripts/setup_database.py
--
-- Row Level Security is ENABLED on every table with no policies: Supabase's public
-- REST API (anon / authenticated keys) can't read or write these tables. The FastAPI
-- backend connects as the database owner, which bypasses RLS.
-- =====================================================================

BEGIN;

DROP TABLE IF EXISTS "interviews" CASCADE;
DROP TABLE IF EXISTS "application_status_history" CASCADE;
DROP TABLE IF EXISTS "application_notes" CASCADE;
DROP TABLE IF EXISTS "applications" CASCADE;
DROP TABLE IF EXISTS "roadmap_items" CASCADE;
DROP TABLE IF EXISTS "resume_analyses" CASCADE;
DROP TABLE IF EXISTS "payment_transactions" CASCADE;
DROP TABLE IF EXISTS "subscription_events" CASCADE;
DROP TABLE IF EXISTS "resume_versions" CASCADE;
DROP TABLE IF EXISTS "payments" CASCADE;
DROP TABLE IF EXISTS "extracted_skills" CASCADE;
DROP TABLE IF EXISTS "career_reports" CASCADE;
DROP TABLE IF EXISTS "user_subscriptions" CASCADE;
DROP TABLE IF EXISTS "saved_projects" CASCADE;
DROP TABLE IF EXISTS "resumes" CASCADE;
DROP TABLE IF EXISTS "job_descriptions" CASCADE;
DROP TABLE IF EXISTS "feature_usage" CASCADE;
DROP TABLE IF EXISTS "admin_audit_log" CASCADE;
DROP TABLE IF EXISTS "users" CASCADE;
DROP TABLE IF EXISTS "subscription_plans" CASCADE;
DROP TABLE IF EXISTS "revoked_tokens" CASCADE;

CREATE TABLE revoked_tokens (
	jti VARCHAR(64) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (jti)
);

CREATE INDEX ix_revoked_tokens_expires_at ON revoked_tokens (expires_at);

CREATE TABLE subscription_plans (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	tier VARCHAR(10) NOT NULL, 
	price_amount INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	interval VARCHAR(10), 
	duration_days INTEGER, 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_plan_tier CHECK (tier in ('free','pro')), 
	CONSTRAINT ck_plan_price CHECK (price_amount >= 0), 
	UNIQUE (code)
);


CREATE TABLE users (
	id SERIAL NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	supabase_id VARCHAR(64), 
	email_verified BOOLEAN NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	is_admin BOOLEAN NOT NULL, 
	target_role VARCHAR(120), 
	target_company VARCHAR(120), 
	experience_level VARCHAR(30), 
	banned_at TIMESTAMP WITH TIME ZONE, 
	ban_reason VARCHAR(300), 
	last_seen_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE UNIQUE INDEX ix_users_supabase_id ON users (supabase_id);

CREATE TABLE admin_audit_log (
	id SERIAL NOT NULL, 
	admin_id INTEGER, 
	admin_email VARCHAR(255) NOT NULL, 
	action VARCHAR(60) NOT NULL, 
	target_user_id INTEGER, 
	target_email VARCHAR(255), 
	details JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(admin_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_admin_audit_log_action ON admin_audit_log (action);
CREATE INDEX ix_admin_audit_log_admin_id ON admin_audit_log (admin_id);
CREATE INDEX ix_admin_audit_log_created_at ON admin_audit_log (created_at);
CREATE INDEX ix_admin_audit_log_target_user_id ON admin_audit_log (target_user_id);

CREATE TABLE feature_usage (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	feature VARCHAR(60) NOT NULL, 
	period VARCHAR(7) NOT NULL, 
	count INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_usage UNIQUE (user_id, feature, period), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_feature_usage_user_id ON feature_usage (user_id);

CREATE TABLE job_descriptions (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	title VARCHAR(200), 
	company VARCHAR(120), 
	text TEXT NOT NULL, 
	parsed JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_job_descriptions_user_id ON job_descriptions (user_id);

CREATE TABLE resumes (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	original_filename VARCHAR(255) NOT NULL, 
	file_type VARCHAR(10) NOT NULL, 
	file_path VARCHAR(500) NOT NULL, 
	file_size INTEGER NOT NULL, 
	raw_text TEXT NOT NULL, 
	parsed JSON NOT NULL, 
	parse_warnings JSON NOT NULL, 
	detected_category VARCHAR(80), 
	category_confidence FLOAT, 
	user_corrected BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_resume_file_type CHECK (file_type in ('pdf','docx')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_resumes_user_id ON resumes (user_id);

CREATE TABLE saved_projects (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	data JSON NOT NULL, 
	status VARCHAR(15) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_project_status CHECK (status in ('saved','in_progress','completed')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_saved_projects_user_id ON saved_projects (user_id);

CREATE TABLE user_subscriptions (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	plan_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	current_period_start TIMESTAMP WITH TIME ZONE, 
	current_period_end TIMESTAMP WITH TIME ZONE, 
	cancel_at_period_end BOOLEAN NOT NULL, 
	cancelled_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_subscription_status CHECK (status in ('free','pro_active','pro_expired','payment_pending','cancelled')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_id) REFERENCES subscription_plans (id)
);

CREATE INDEX ix_user_subscriptions_user_id ON user_subscriptions (user_id);

CREATE TABLE career_reports (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	resume_id INTEGER, 
	kind VARCHAR(40) NOT NULL, 
	target_company VARCHAR(120), 
	target_role VARCHAR(120), 
	input JSON NOT NULL, 
	result JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE SET NULL
);

CREATE INDEX ix_career_reports_kind ON career_reports (kind);
CREATE INDEX ix_career_reports_user_id ON career_reports (user_id);

CREATE TABLE extracted_skills (
	id SERIAL NOT NULL, 
	resume_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	category VARCHAR(80) NOT NULL, 
	evidence VARCHAR(20) NOT NULL, 
	confidence FLOAT NOT NULL, 
	source VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_resume_skill UNIQUE (resume_id, name), 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE CASCADE
);

CREATE INDEX ix_extracted_skills_resume_id ON extracted_skills (resume_id);

CREATE TABLE payments (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	plan_id INTEGER NOT NULL, 
	subscription_id INTEGER, 
	provider VARCHAR(20) NOT NULL, 
	provider_order_id VARCHAR(100) NOT NULL, 
	provider_payment_id VARCHAR(100), 
	amount INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	receipt_number VARCHAR(40) NOT NULL, 
	failure_reason VARCHAR(300), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	paid_at TIMESTAMP WITH TIME ZONE, 
	refunded_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_payment_status CHECK (status in ('created','paid','failed','refunded')), 
	CONSTRAINT ck_payment_amount CHECK (amount >= 0), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_id) REFERENCES subscription_plans (id), 
	FOREIGN KEY(subscription_id) REFERENCES user_subscriptions (id) ON DELETE SET NULL, 
	UNIQUE (provider_order_id), 
	UNIQUE (provider_payment_id), 
	UNIQUE (receipt_number)
);

CREATE INDEX ix_payments_status ON payments (status);
CREATE INDEX ix_payments_user_id ON payments (user_id);

CREATE TABLE resume_versions (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	resume_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	target_company VARCHAR(120), 
	target_role VARCHAR(120), 
	content JSON NOT NULL, 
	text TEXT NOT NULL, 
	source VARCHAR(20) NOT NULL, 
	analysis_id INTEGER, 
	last_ats_score FLOAT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE CASCADE
);

CREATE INDEX ix_resume_versions_resume_id ON resume_versions (resume_id);
CREATE INDEX ix_resume_versions_user_id ON resume_versions (user_id);

CREATE TABLE subscription_events (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	subscription_id INTEGER, 
	event_type VARCHAR(60) NOT NULL, 
	provider_event_id VARCHAR(120), 
	payload JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(subscription_id) REFERENCES user_subscriptions (id) ON DELETE SET NULL, 
	UNIQUE (provider_event_id)
);

CREATE INDEX ix_subscription_events_user_id ON subscription_events (user_id);

CREATE TABLE payment_transactions (
	id SERIAL NOT NULL, 
	payment_id INTEGER NOT NULL, 
	type VARCHAR(30) NOT NULL, 
	provider_ref VARCHAR(120), 
	amount INTEGER, 
	status VARCHAR(30) NOT NULL, 
	details JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(payment_id) REFERENCES payments (id) ON DELETE CASCADE
);

CREATE INDEX ix_payment_transactions_payment_id ON payment_transactions (payment_id);

CREATE TABLE resume_analyses (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	resume_id INTEGER NOT NULL, 
	version_id INTEGER, 
	job_description_id INTEGER NOT NULL, 
	ats_score FLOAT NOT NULL, 
	rating VARCHAR(20) NOT NULL, 
	semantic_score FLOAT, 
	fit_label VARCHAR(20), 
	similarity_method VARCHAR(30), 
	result JSON NOT NULL, 
	model_versions JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_ats_range CHECK (ats_score >= 0 AND ats_score <= 100), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE CASCADE, 
	FOREIGN KEY(version_id) REFERENCES resume_versions (id) ON DELETE SET NULL, 
	FOREIGN KEY(job_description_id) REFERENCES job_descriptions (id) ON DELETE CASCADE
);

CREATE INDEX ix_analysis_user_created ON resume_analyses (user_id, created_at);
CREATE INDEX ix_resume_analyses_created_at ON resume_analyses (created_at);
CREATE INDEX ix_resume_analyses_job_description_id ON resume_analyses (job_description_id);
CREATE INDEX ix_resume_analyses_resume_id ON resume_analyses (resume_id);
CREATE INDEX ix_resume_analyses_user_id ON resume_analyses (user_id);

CREATE TABLE roadmap_items (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	report_id INTEGER NOT NULL, 
	title VARCHAR(250) NOT NULL, 
	category VARCHAR(40) NOT NULL, 
	priority VARCHAR(10) NOT NULL, 
	reason TEXT NOT NULL, 
	evidence TEXT, 
	status VARCHAR(15) NOT NULL, 
	position INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_roadmap_priority CHECK (priority in ('high','medium','optional')), 
	CONSTRAINT ck_roadmap_status CHECK (status in ('todo','in_progress','done')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(report_id) REFERENCES career_reports (id) ON DELETE CASCADE
);

CREATE INDEX ix_roadmap_items_report_id ON roadmap_items (report_id);
CREATE INDEX ix_roadmap_items_user_id ON roadmap_items (user_id);

CREATE TABLE applications (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	company VARCHAR(120) NOT NULL, 
	job_title VARCHAR(200) NOT NULL, 
	job_url VARCHAR(500), 
	location VARCHAR(120), 
	application_date DATE, 
	status VARCHAR(20) NOT NULL, 
	resume_version_id INTEGER, 
	analysis_id INTEGER, 
	notes_summary TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_application_status CHECK (status in ('saved','applied','assessment','interview','offer','rejected')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_version_id) REFERENCES resume_versions (id) ON DELETE SET NULL, 
	FOREIGN KEY(analysis_id) REFERENCES resume_analyses (id) ON DELETE SET NULL
);

CREATE INDEX ix_applications_status ON applications (status);
CREATE INDEX ix_applications_user_id ON applications (user_id);

CREATE TABLE application_notes (
	id SERIAL NOT NULL, 
	application_id INTEGER NOT NULL, 
	content TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
);

CREATE INDEX ix_application_notes_application_id ON application_notes (application_id);

CREATE TABLE application_status_history (
	id SERIAL NOT NULL, 
	application_id INTEGER NOT NULL, 
	old_status VARCHAR(20), 
	new_status VARCHAR(20) NOT NULL, 
	changed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
);

CREATE INDEX ix_application_status_history_application_id ON application_status_history (application_id);

CREATE TABLE interviews (
	id SERIAL NOT NULL, 
	application_id INTEGER NOT NULL, 
	scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	round_name VARCHAR(120) NOT NULL, 
	mode VARCHAR(40), 
	notes TEXT, 
	outcome VARCHAR(40), 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
);

CREATE INDEX ix_interviews_application_id ON interviews (application_id);

ALTER TABLE resume_versions ADD CONSTRAINT fk_resume_versions_analysis_id FOREIGN KEY(analysis_id) REFERENCES resume_analyses (id) ON DELETE SET NULL;

-- Lock the tables away from Supabase's auto-generated REST API (see header).
ALTER TABLE "revoked_tokens" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "subscription_plans" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "users" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "admin_audit_log" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "feature_usage" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "job_descriptions" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "resumes" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "saved_projects" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "user_subscriptions" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "career_reports" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "extracted_skills" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "payments" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "resume_versions" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "subscription_events" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "payment_transactions" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "resume_analyses" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "roadmap_items" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "applications" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "application_notes" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "application_status_history" ENABLE ROW LEVEL SECURITY;
ALTER TABLE "interviews" ENABLE ROW LEVEL SECURITY;

COMMIT;
