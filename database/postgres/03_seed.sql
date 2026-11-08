-- Reference data: subscription plans (prices in paise). The backend re-syncs these rows from
-- PRO_MONTHLY_PRICE / PRO_YEARLY_PRICE in .env on every start; this only makes a fresh database usable.
INSERT INTO subscription_plans (code, name, tier, price_amount, currency, interval, duration_days, is_active)
VALUES ('free',        'Free',        'free',      0, 'INR', NULL,    NULL, true),
       ('pro_monthly', 'Pro Monthly', 'pro',   29900, 'INR', 'month',   30, true),
       ('pro_yearly',  'Pro Yearly',  'pro',  249900, 'INR', 'year',   365, true)
ON CONFLICT (code) DO NOTHING;
