# Changelog

## v3.4.0 — March 2026

- Added Databricks as a supported data source connector
- Webhook signature verification now uses HMAC-SHA256 (previously HMAC-SHA1) — existing webhooks continue to work but new webhooks default to SHA256
- Fixed a bug where scheduled refreshes could silently fail if the underlying data source credential expired without sending a notification email
- Query timeout for Pro plan increased from 60 seconds to 120 seconds

## v3.3.0 — January 2026

- Introduced threshold-based alerting for Pro and Enterprise plans
- Slack integration now supports OAuth (previously required manual webhook configuration)
- Deprecated the legacy `/v0/queries` API endpoint. It will be removed in v4.0.0. Migrate to `/v1/queries/run`.

## v3.2.1 — November 2025

- Fixed an issue where audit logs were not capturing permission changes made via the API
- Improved dashboard load performance for dashboards with more than 15 widgets

## v3.2.0 — October 2025

- Added Microsoft Teams integration via incoming webhooks
- Increased maximum API key count per workspace from 5 to 10
- Free plan query limit increased from 250/month to 500/month

## v3.1.0 — August 2025

- Introduced shared query cache for dashboards, reducing redundant query execution across widgets on the same data source
- Added Zapier integration (Pro and Enterprise only)
- Fixed a security issue where deactivated API keys could still authenticate for up to 5 minutes after revocation due to a caching bug. All customers were notified per responsible disclosure policy.

## v3.0.0 — June 2025

- Major redesign of the dashboard editor
- Breaking change: the `filters` field in the dashboard export JSON schema was renamed to `filter_config`. Scripts relying on the old field name must be updated.
- Removed support for Internet Explorer 11

## v2.9.0 — April 2025

- Added Google Sheets as a data source connector
- Two-factor authentication (TOTP) introduced for all plans

## Upcoming (Not Yet Released)

The following features are on the public roadmap but not yet available in any plan: real-time Salesforce sync, SAP integration, hardware security key (FIDO2) support for 2FA, and a native mobile app. No committed release dates have been announced for any of these.
