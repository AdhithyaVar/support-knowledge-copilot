# Troubleshooting Guide

## Connection Errors

### "Connection refused" when adding a database data source

This almost always means the Nexus Cloud IP range (34.120.0.0/16) is not allowlisted on your database firewall. Add this range to your database's inbound rules and retry. If you are using a cloud-managed database (RDS, Cloud SQL), check the VPC security group rules, not just the database-level firewall.

### "SSL handshake failed"

Nexus Cloud requires TLS 1.2 or higher for all database connections. If your database only supports TLS 1.0 or 1.1, the connection will fail with this error. Upgrade your database engine or, for PostgreSQL, ensure `ssl_min_protocol_version` is set to `TLSv1.2` or higher.

### "Authentication failed" despite correct credentials

Check whether your database requires a specific SSL mode. Nexus Cloud defaults to `require` SSL mode. If your database uses `verify-full`, you must upload a CA certificate in the data source's Advanced Settings.

### Queries hang and eventually time out

This is usually caused by long-running queries against large tables without proper indexing, or by lock contention on the source database. Check your database's slow query log. Nexus Cloud query timeouts are 30 seconds on Free, 120 on Pro, and 300 on Enterprise — a query that needs more time than your plan allows will always time out regardless of database performance.

## Dashboard Issues

### Widget shows "No data" but the underlying query returns rows

This typically happens when a widget's date filter is set to a relative range (e.g., "last 7 days") that excludes all rows in a dataset with older timestamps. Check the widget's filter configuration, not the underlying query.

### Dashboard loads slowly

Each widget on a dashboard runs its query independently unless "Shared query cache" is enabled in dashboard settings. For dashboards with more than 10 widgets pulling from the same data source, enabling shared query cache can reduce load time significantly, since repeated identical queries are deduplicated within the cache window.

### Scheduled refresh did not run

Scheduled refreshes are only available on Pro and Enterprise plans. If you recently downgraded from Pro to Free, all scheduled refreshes for that workspace are automatically disabled. Re-upgrading restores previously configured schedules within the 60-day grace period.

## Login and Access Issues

### "Your invitation has expired"

Invitations expire after 7 days. Ask a workspace Admin to resend the invitation from Settings → Members.

### Locked out after password reset

Password reset links are valid for 1 hour. If the link expired, request a new one from the login page. There is no way to manually extend link expiration.

### Two-factor authentication codes not working

Nexus Cloud 2FA uses time-based one-time passwords (TOTP) with a 30-second window. If your authenticator app's clock has drifted, codes will be rejected even though they display correctly. Ensure your device's system time is synced.

## Data Source Sync Issues

### Google Sheets connection stops updating

Google Sheets connections require re-authentication every 90 days due to Google's OAuth token expiration policy. When the token expires, Nexus Cloud sends an email notification and the data source shows a "Reconnect required" badge.

### Salesforce data appears stale

Salesforce connections sync on a schedule you configure, with a minimum interval of 15 minutes. There is no real-time sync option for Salesforce as of the current platform version.

## When to Contact Support

If none of the above resolves your issue, contact support with your workspace ID (found in Settings → General), the exact error message, and a timestamp of when the issue occurred. Free plan users should use the community forum at community.nexuscloud.io. Pro users get email support with a 48-hour response target. Enterprise users should use the priority support channel provided by their customer success manager, with a 4-hour response target.
