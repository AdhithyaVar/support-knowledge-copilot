# Integrations

Nexus Cloud integrates with a range of third-party tools for notifications, data import, and workflow automation.

## Slack Integration

Connect Slack from **Settings → Integrations → Slack → Connect**. You will be redirected to Slack's OAuth consent screen. After authorizing, choose a default channel for notifications.

Once connected, you can configure alerts to post to Slack when:
- A scheduled dashboard refresh fails
- A metric crosses a threshold you define (Pro and Enterprise only)
- A team member is added to the workspace

Slack notifications are rate-limited to 1 message per alert rule per 5 minutes to prevent channel flooding, even if the underlying condition triggers repeatedly.

## Microsoft Teams Integration

Similar to Slack, Teams integration is configured via an incoming webhook URL that you generate in Teams and paste into Nexus Cloud's Settings → Integrations → Teams page. Unlike Slack, Teams integration does not support OAuth and must be manually reconfigured if the webhook URL is regenerated.

## Zapier

Nexus Cloud has an official Zapier app supporting these triggers: "New Dashboard Created," "Query Threshold Exceeded," and "Data Source Sync Failed." Available actions include "Run Saved Query" and "Export Dashboard Snapshot." Zapier integration requires a Pro or Enterprise plan; it is not available on Free.

## Webhooks

Custom webhooks can be configured from **Settings → Integrations → Webhooks → Add Webhook**. You provide a target URL and select event types. Nexus Cloud sends a POST request with a JSON payload and signs it using HMAC-SHA256 in the `X-Nexus-Signature` header. Verify this signature using your webhook secret, shown once at creation time and never displayed again.

Webhook delivery is retried up to 5 times with exponential backoff (1 min, 5 min, 15 min, 1 hour, 6 hours) if your endpoint does not return a 2xx response. After 5 failed attempts, the webhook is automatically disabled and an email notification is sent to workspace Admins.

## Data Source Integrations

Supported data source connectors:

**Databases:** PostgreSQL, MySQL, Microsoft SQL Server, Oracle, MariaDB

**Cloud data warehouses:** Snowflake, BigQuery, Amazon Redshift, Databricks

**Cloud storage:** Amazon S3, Google Cloud Storage, Azure Blob Storage

**SaaS applications:** Salesforce, HubSpot, Google Sheets, Stripe, Zendesk

Each connector has different sync capabilities. Database and warehouse connectors support live queries (query runs directly against source at request time) or scheduled sync (data copied into Nexus Cloud's internal cache on a schedule). SaaS application connectors only support scheduled sync — live queries are not available for Salesforce, HubSpot, Stripe, or Zendesk.

## API-Based Custom Integrations

For integrations not natively supported, use the REST API (see API Reference) to push data into Nexus Cloud via the `/v1/datasources/custom/ingest` endpoint, or pull data out for use in your own systems.

## What's Not Supported

Nexus Cloud does not currently integrate with SAP, Workday, or Oracle NetSuite. There is no native mobile push notification integration — alerts can only be delivered via email, Slack, Teams, or webhooks.
