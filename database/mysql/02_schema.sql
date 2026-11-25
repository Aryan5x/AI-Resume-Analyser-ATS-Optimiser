-- =====================================================================
-- AI Resume Analyzer & ATS Optimizer - MySQL schema (alternative to PostgreSQL)
-- Generated from backend/app/models by backend/scripts/export_schema.py.
--     mysql -u resume_app -p resume_analyzer < database/mysql/02_schema.sql
-- =====================================================================
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS `interviews`;
DROP TABLE IF EXISTS `application_status_history`;
DROP TABLE IF EXISTS `application_notes`;
DROP TABLE IF EXISTS `applications`;
DROP TABLE IF EXISTS `roadmap_items`;
DROP TABLE IF EXISTS `resume_analyses`;
DROP TABLE IF EXISTS `payment_transactions`;
DROP TABLE IF EXISTS `subscription_events`;
DROP TABLE IF EXISTS `resume_versions`;
DROP TABLE IF EXISTS `payments`;
DROP TABLE IF EXISTS `extracted_skills`;
DROP TABLE IF EXISTS `career_reports`;
DROP TABLE IF EXISTS `user_subscriptions`;
DROP TABLE IF EXISTS `saved_projects`;
DROP TABLE IF EXISTS `resumes`;
DROP TABLE IF EXISTS `job_descriptions`;
DROP TABLE IF EXISTS `feature_usage`;
DROP TABLE IF EXISTS `admin_audit_log`;
DROP TABLE IF EXISTS `users`;
DROP TABLE IF EXISTS `subscription_plans`;
DROP TABLE IF EXISTS `revoked_tokens`;

CREATE TABLE revoked_tokens (
	jti VARCHAR(64) NOT NULL, 
	expires_at DATETIME NOT NULL, 
	PRIMARY KEY (jti)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_revoked_tokens_expires_at ON revoked_tokens (expires_at);

CREATE TABLE subscription_plans (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	tier VARCHAR(10) NOT NULL, 
	price_amount INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	`interval` VARCHAR(10), 
	duration_days INTEGER, 
	is_active BOOL NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_plan_tier CHECK (tier in ('free','pro')), 
	CONSTRAINT ck_plan_price CHECK (price_amount >= 0), 
	UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	supabase_id VARCHAR(64), 
	email_verified BOOL NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	is_active BOOL NOT NULL, 
	is_admin BOOL NOT NULL, 
	target_role VARCHAR(120), 
	target_company VARCHAR(120), 
	experience_level VARCHAR(30), 
	banned_at DATETIME, 
	ban_reason VARCHAR(300), 
	last_seen_at DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE UNIQUE INDEX ix_users_supabase_id ON users (supabase_id);

CREATE TABLE admin_audit_log (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	admin_id INTEGER, 
	admin_email VARCHAR(255) NOT NULL, 
	action VARCHAR(60) NOT NULL, 
	target_user_id INTEGER, 
	target_email VARCHAR(255), 
	details JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(admin_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(target_user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_admin_audit_log_action ON admin_audit_log (action);
CREATE INDEX ix_admin_audit_log_admin_id ON admin_audit_log (admin_id);
CREATE INDEX ix_admin_audit_log_created_at ON admin_audit_log (created_at);
CREATE INDEX ix_admin_audit_log_target_user_id ON admin_audit_log (target_user_id);

CREATE TABLE feature_usage (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	feature VARCHAR(60) NOT NULL, 
	period VARCHAR(7) NOT NULL, 
	count INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_usage UNIQUE (user_id, feature, period), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_feature_usage_user_id ON feature_usage (user_id);

CREATE TABLE job_descriptions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	title VARCHAR(200), 
	company VARCHAR(120), 
	text TEXT NOT NULL, 
	parsed JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_job_descriptions_user_id ON job_descriptions (user_id);

CREATE TABLE resumes (
	id INTEGER NOT NULL AUTO_INCREMENT, 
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
	user_corrected BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_resume_file_type CHECK (file_type in ('pdf','docx')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_resumes_user_id ON resumes (user_id);

CREATE TABLE saved_projects (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	data JSON NOT NULL, 
	status VARCHAR(15) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_project_status CHECK (status in ('saved','in_progress','completed')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_saved_projects_user_id ON saved_projects (user_id);

CREATE TABLE user_subscriptions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	plan_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	current_period_start DATETIME, 
	current_period_end DATETIME, 
	cancel_at_period_end BOOL NOT NULL, 
	cancelled_at DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_subscription_status CHECK (status in ('free','pro_active','pro_expired','payment_pending','cancelled')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_id) REFERENCES subscription_plans (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_user_subscriptions_user_id ON user_subscriptions (user_id);

CREATE TABLE career_reports (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	resume_id INTEGER, 
	kind VARCHAR(40) NOT NULL, 
	target_company VARCHAR(120), 
	target_role VARCHAR(120), 
	input JSON NOT NULL, 
	result JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_career_reports_kind ON career_reports (kind);
CREATE INDEX ix_career_reports_user_id ON career_reports (user_id);

CREATE TABLE extracted_skills (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	resume_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	category VARCHAR(80) NOT NULL, 
	evidence VARCHAR(20) NOT NULL, 
	confidence FLOAT NOT NULL, 
	source VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_resume_skill UNIQUE (resume_id, name), 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_extracted_skills_resume_id ON extracted_skills (resume_id);

CREATE TABLE payments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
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
	created_at DATETIME NOT NULL, 
	paid_at DATETIME, 
	refunded_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_payment_status CHECK (status in ('created','paid','failed','refunded')), 
	CONSTRAINT ck_payment_amount CHECK (amount >= 0), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(plan_id) REFERENCES subscription_plans (id), 
	FOREIGN KEY(subscription_id) REFERENCES user_subscriptions (id) ON DELETE SET NULL, 
	UNIQUE (provider_order_id), 
	UNIQUE (provider_payment_id), 
	UNIQUE (receipt_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_payments_status ON payments (status);
CREATE INDEX ix_payments_user_id ON payments (user_id);

CREATE TABLE resume_versions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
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
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_resume_versions_resume_id ON resume_versions (resume_id);
CREATE INDEX ix_resume_versions_user_id ON resume_versions (user_id);

CREATE TABLE subscription_events (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER, 
	subscription_id INTEGER, 
	event_type VARCHAR(60) NOT NULL, 
	provider_event_id VARCHAR(120), 
	payload JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(subscription_id) REFERENCES user_subscriptions (id) ON DELETE SET NULL, 
	UNIQUE (provider_event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_subscription_events_user_id ON subscription_events (user_id);

CREATE TABLE payment_transactions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	payment_id INTEGER NOT NULL, 
	type VARCHAR(30) NOT NULL, 
	provider_ref VARCHAR(120), 
	amount INTEGER, 
	status VARCHAR(30) NOT NULL, 
	details JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(payment_id) REFERENCES payments (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_payment_transactions_payment_id ON payment_transactions (payment_id);

CREATE TABLE resume_analyses (
	id INTEGER NOT NULL AUTO_INCREMENT, 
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
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_ats_range CHECK (ats_score >= 0 AND ats_score <= 100), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_id) REFERENCES resumes (id) ON DELETE CASCADE, 
	FOREIGN KEY(version_id) REFERENCES resume_versions (id) ON DELETE SET NULL, 
	FOREIGN KEY(job_description_id) REFERENCES job_descriptions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_analysis_user_created ON resume_analyses (user_id, created_at);
CREATE INDEX ix_resume_analyses_created_at ON resume_analyses (created_at);
CREATE INDEX ix_resume_analyses_job_description_id ON resume_analyses (job_description_id);
CREATE INDEX ix_resume_analyses_resume_id ON resume_analyses (resume_id);
CREATE INDEX ix_resume_analyses_user_id ON resume_analyses (user_id);

CREATE TABLE roadmap_items (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	report_id INTEGER NOT NULL, 
	title VARCHAR(250) NOT NULL, 
	category VARCHAR(40) NOT NULL, 
	priority VARCHAR(10) NOT NULL, 
	reason TEXT NOT NULL, 
	evidence TEXT, 
	status VARCHAR(15) NOT NULL, 
	position INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_roadmap_priority CHECK (priority in ('high','medium','optional')), 
	CONSTRAINT ck_roadmap_status CHECK (status in ('todo','in_progress','done')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(report_id) REFERENCES career_reports (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_roadmap_items_report_id ON roadmap_items (report_id);
CREATE INDEX ix_roadmap_items_user_id ON roadmap_items (user_id);

CREATE TABLE applications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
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
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_application_status CHECK (status in ('saved','applied','assessment','interview','offer','rejected')), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(resume_version_id) REFERENCES resume_versions (id) ON DELETE SET NULL, 
	FOREIGN KEY(analysis_id) REFERENCES resume_analyses (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_applications_status ON applications (status);
CREATE INDEX ix_applications_user_id ON applications (user_id);

CREATE TABLE application_notes (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	application_id INTEGER NOT NULL, 
	content TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_application_notes_application_id ON application_notes (application_id);

CREATE TABLE application_status_history (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	application_id INTEGER NOT NULL, 
	old_status VARCHAR(20), 
	new_status VARCHAR(20) NOT NULL, 
	changed_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_application_status_history_application_id ON application_status_history (application_id);

CREATE TABLE interviews (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	application_id INTEGER NOT NULL, 
	scheduled_at DATETIME NOT NULL, 
	round_name VARCHAR(120) NOT NULL, 
	mode VARCHAR(40), 
	notes TEXT, 
	outcome VARCHAR(40), 
	PRIMARY KEY (id), 
	FOREIGN KEY(application_id) REFERENCES applications (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX ix_interviews_application_id ON interviews (application_id);

ALTER TABLE resume_versions ADD CONSTRAINT fk_resume_versions_analysis_id FOREIGN KEY(analysis_id) REFERENCES resume_analyses (id) ON DELETE SET NULL;

SET FOREIGN_KEY_CHECKS = 1;
