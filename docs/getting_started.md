# Getting Started with Nexus Cloud

Nexus Cloud is a cloud-based business intelligence and data analytics platform. This guide walks you through account creation, workspace setup, and running your first analysis.

## Account Creation

To create a Nexus Cloud account, navigate to app.nexuscloud.io/signup and provide your work email address. Personal email addresses (Gmail, Outlook.com, Yahoo) are accepted only on the Free plan. After submission, you will receive a verification email within two minutes. Click the link in that email to activate your account. The link expires after 24 hours.

If you do not receive the verification email, check your spam folder. Emails are sent from noreply@nexuscloud.io. If you use a custom email domain, ask your IT team to whitelist this address.

## Workspace Setup

When you log in for the first time, you are prompted to create a workspace. A workspace is the top-level container for your projects, data sources, and team members. Choose a workspace name carefully — it appears in all shared URLs and cannot be changed after creation.

Workspace names must be between 3 and 30 characters, contain only lowercase letters, numbers, and hyphens, and must be globally unique across all Nexus Cloud accounts.

## Inviting Team Members

Open **Settings → Members** from the sidebar. Enter the email address of each team member and assign a role:

- **Viewer**: can view dashboards and reports but cannot edit or create anything.
- **Editor**: can create and modify projects, connect data sources, and run queries.
- **Admin**: has full access including billing management and workspace settings.

Invitations expire after 7 days. Resend an invitation from the same Members page.

## Connecting Your First Data Source

Nexus Cloud connects to databases, cloud storage, and SaaS applications. To add a data source, go to **Data Sources → Add New** and select your connection type. Supported connection types include PostgreSQL, MySQL, BigQuery, Snowflake, Amazon S3, Google Sheets, and Salesforce.

For database connections, you will need the hostname, port, database name, username, and password. Nexus Cloud connects from IP range 34.120.0.0/16 — add this range to your database firewall allowlist before testing the connection.

## Creating Your First Dashboard

Navigate to **Projects → New Project**. Select **Dashboard** as the project type. You can add widgets by clicking the plus icon in any empty grid cell. Each widget can be bound to a saved query or a live data source query.

## Free Plan Limits

On the Free plan, you can connect up to 2 data sources, create up to 5 dashboards, and run up to 500 queries per month. Query results are cached for 1 hour. Scheduled refreshes are not available on the Free plan.
