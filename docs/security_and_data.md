# Security and Data Handling

## Data Encryption

All data in transit between your browser, the Nexus Cloud API, and connected data sources is encrypted using TLS 1.2 or higher. Data at rest in Nexus Cloud's internal storage (cached query results, uploaded files, dashboard configurations) is encrypted using AES-256.

## Data Residency

Nexus Cloud's primary infrastructure runs in AWS us-east-1. Enterprise customers can request EU data residency (eu-west-1) at contract signing; this cannot be changed after workspace creation without a full data migration performed by the Nexus Cloud infrastructure team.

## Credential Storage

Database and data source credentials are encrypted using envelope encryption with AWS KMS before storage. Nexus Cloud employees do not have direct access to decrypted credentials in the production environment; access requires a break-glass procedure that is logged and requires two-person approval.

## Single Sign-On (SSO)

SSO via SAML 2.0 is available exclusively on the Enterprise plan. Supported identity providers include Okta, Azure AD, OneLogin, and any generic SAML 2.0-compliant IdP. SSO configuration requires an Enterprise Admin to upload the IdP metadata XML file in Settings → Security → SSO.

When SSO is enabled for a workspace, password-based login is disabled for all members except the workspace owner, who retains a password-based break-glass login option.

## Two-Factor Authentication

2FA is available on all plans and is optional except on Enterprise, where workspace Admins can enforce it for all members via Settings → Security → Require 2FA. Nexus Cloud supports TOTP-based 2FA (Google Authenticator, Authy, 1Password) but does not currently support SMS-based 2FA or hardware security keys (FIDO2/WebAuthn).

## Audit Logs

Audit logs record login events, permission changes, data source additions/removals, and query executions above 1,000 rows. Free plan workspaces do not have access to audit logs. Pro plan workspaces retain 90 days of audit log history. Enterprise plans have unlimited retention and can export logs via API or to an external SIEM via the audit log streaming feature.

## Compliance Certifications

Nexus Cloud is SOC 2 Type II certified, with the report available to Enterprise customers under NDA via the Trust Center. Nexus Cloud is not currently HIPAA compliant and should not be used to process protected health information (PHI). GDPR compliance documentation, including a signed DPA, is available for all customers regardless of plan upon request to legal@nexuscloud.io.

## Data Deletion

When a workspace is deleted, all associated data — including cached query results, dashboards, and uploaded files — is permanently deleted within 30 days. Data source credentials are deleted immediately upon workspace deletion, not after the 30-day window. There is no way to recover a deleted workspace after this period.

Individual data sources can be removed at any time from Settings → Data Sources; this immediately revokes cached credentials but does not delete historical query result caches, which expire according to your plan's data retention policy (30 days Free, 1 year Pro, unlimited Enterprise).

## Vulnerability Disclosure

Security researchers can report vulnerabilities to security@nexuscloud.io. Nexus Cloud does not currently run a public bug bounty program but does provide acknowledgment credit for responsibly disclosed vulnerabilities.
