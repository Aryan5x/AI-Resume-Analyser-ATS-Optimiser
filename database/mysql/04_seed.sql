-- =====================================================================
-- Reference data: subscription plans.
--     mysql -u resume_app -p resume_analyzer < database/mysql/04_seed.sql
-- Prices are in minor units (paise). The backend re-syncs these rows from
-- PRO_MONTHLY_PRICE / PRO_YEARLY_PRICE in .env on every start, so .env is the
-- single source of truth; this file only makes a fresh database usable.
-- =====================================================================
INSERT INTO subscription_plans (code, name, tier, price_amount, currency, `interval`, duration_days, is_active)
VALUES ('free',        'Free',        'free',      0, 'INR', NULL,    NULL, 1),
       ('pro_monthly', 'Pro Monthly', 'pro',   29900, 'INR', 'month',   30, 1),
       ('pro_yearly',  'Pro Yearly',  'pro',  249900, 'INR', 'year',   365, 1)
ON DUPLICATE KEY UPDATE name = VALUES(name), tier = VALUES(tier);

SELECT code, name, fn_money(price_amount, currency) AS price, duration_days FROM subscription_plans;
