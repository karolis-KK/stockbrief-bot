-- Run once as migration owner after migrations. Set passwords separately.
BEGIN;
CREATE ROLE stockbrief_sender LOGIN;
CREATE ROLE stockbrief_api LOGIN;
REVOKE ALL ON SCHEMA stockbrief FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA stockbrief FROM PUBLIC;
GRANT USAGE ON SCHEMA stockbrief TO stockbrief_sender, stockbrief_api;
GRANT USAGE ON TYPE stockbrief.asset_type TO stockbrief_sender, stockbrief_api;
GRANT SELECT ON stockbrief.stocks, stockbrief.alembic_version TO stockbrief_sender;
GRANT SELECT, INSERT, UPDATE ON stockbrief.weekly_deliveries TO stockbrief_sender;
GRANT SELECT, INSERT, DELETE ON stockbrief.stocks TO stockbrief_api;
COMMIT;
