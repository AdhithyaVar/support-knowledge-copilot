# Billing and Plans

Nexus Cloud offers three subscription tiers: Free, Pro, and Enterprise.

## Plan Comparison

| Feature                  | Free       | Pro           | Enterprise    |
|--------------------------|-----------|---------------|---------------|
| Price                    | $0/month  | $49/seat/month| Custom        |
| Data sources             | 2         | Unlimited     | Unlimited     |
| Dashboards               | 5         | Unlimited     | Unlimited     |
| Queries per month        | 500       | 10,000        | Unlimited     |
| Query timeout            | 30 sec    | 120 sec       | 300 sec       |
| API requests per minute  | 10        | 60            | 300           |
| Scheduled refreshes      | No        | Yes (up to 20)| Yes (unlimited)|
| Data retention           | 30 days   | 1 year        | Unlimited     |
| SSO / SAML               | No        | No            | Yes           |
| Audit logs               | No        | 90 days       | Unlimited     |
| Support                  | Community | Email (48h)   | Priority (4h) |
| SLA uptime               | None      | 99.5%         | 99.9%         |

## Upgrading to Pro

Upgrade from **Settings → Billing → Upgrade to Pro**. You will be charged immediately on a per-seat basis. A seat is counted for each workspace member with an Editor or Admin role. Viewer-role members do not consume a seat and are free on all plans.

Example: a workspace with 3 Admins, 5 Editors, and 10 Viewers costs 8 seats × $49 = $392/month.

## Annual Billing Discount

Choosing annual billing instead of monthly gives a 20% discount. Annual billing cannot be changed to monthly mid-cycle. Unused months are not refunded if you cancel early.

## Downgrading

Downgrading from Pro to Free takes effect at the end of the current billing cycle. After downgrade, dashboards and data sources that exceed Free plan limits become read-only and are retained for 60 days. If you re-upgrade within 60 days, they are restored automatically.

## Enterprise Plan

Enterprise pricing is negotiated per contract. Contact sales@nexuscloud.io. Enterprise contracts require a minimum of 10 seats and a 12-month commitment. Enterprise features include SSO/SAML 2.0, custom data retention, a dedicated customer success manager, on-premise deployment options, and a signed DPA (Data Processing Agreement).

## Payment Methods

Nexus Cloud accepts Visa, Mastercard, American Express, and wire transfer (Enterprise only). All transactions are processed in USD. Invoices are issued monthly or annually depending on your billing cycle and are available from **Settings → Billing → Invoices**.

## Refund Policy

Nexus Cloud does not issue refunds for partial months. If you believe you were charged incorrectly, contact billing@nexuscloud.io within 30 days of the charge.

## What Happens When You Exceed Limits

On the Free plan, once you reach 500 queries per month all query execution is paused until the monthly counter resets. The reset happens on the first day of each calendar month at 00:00 UTC. Scheduled refreshes and API-triggered queries count toward the monthly limit.

On the Pro plan, exceeding 10,000 queries per month triggers a $0.005 per-query overage charge for the remainder of the billing cycle. A warning email is sent when you reach 80% and 100% of your monthly allocation.
