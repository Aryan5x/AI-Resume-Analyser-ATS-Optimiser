-- =====================================================================
-- Step 1 (run ONCE as an administrator) - database + application user
--
--   1. Replace CHANGE_ME_STRONG_PASSWORD below with a password of your choice
--      (and put the same password in DATABASE_URL in your .env file).
--   2. From a terminal:
--        mysql -u root -p < database/mysql/01_create_database.sql
-- =====================================================================

CREATE DATABASE IF NOT EXISTS resume_analyzer
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'resume_app'@'localhost' IDENTIFIED BY 'CHANGE_ME_STRONG_PASSWORD';

-- Least privilege: only this database. Includes the rights needed for the
-- stored procedures, functions, triggers, views and events in 03_routines.sql.
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES,
      CREATE VIEW, SHOW VIEW, CREATE ROUTINE, ALTER ROUTINE, EXECUTE, TRIGGER, EVENT,
      LOCK TABLES, CREATE TEMPORARY TABLES
  ON resume_analyzer.* TO 'resume_app'@'localhost';
FLUSH PRIVILEGES;

-- Stored functions are created by a non-SUPER user while binary logging is on
-- (the MySQL 8+ default). This setting allows that; functions in this project
-- are declared DETERMINISTIC / READS SQL DATA.
SET GLOBAL log_bin_trust_function_creators = 1;

-- Enables the daily subscription-expiry event (ev_expire_subscriptions).
SET GLOBAL event_scheduler = ON;

SELECT 'Database resume_analyzer and user resume_app are ready.' AS status;
