# API Reference

The Nexus Cloud REST API allows you to programmatically manage data sources, run queries, and retrieve dashboard data. The API follows REST conventions and returns JSON responses.

## Authentication

All API requests must include an API key in the Authorization header:

```
Authorization: Bearer YOUR_API_KEY
```

Generate an API key from **Settings → API Keys**. Each key is associated with a specific workspace. A workspace can have up to 10 active API keys. Keys can be revoked at any time from the same settings page.

API keys do not expire automatically. However, if no request has been made with a key for 90 consecutive days, the key is automatically deactivated. A deactivated key can be reactivated from the API Keys settings page within 30 days; after that it is permanently deleted.

## Base URL

All API endpoints use the following base URL:

```
https://api.nexuscloud.io/v1
```

## Rate Limits

Rate limits are applied per API key and per workspace:

| Plan       | Requests per minute | Requests per day |
|------------|--------------------:|----------------:|
| Free       | 10                  | 500             |
| Pro        | 60                  | 10,000          |
| Enterprise | 300                 | Unlimited       |

When a rate limit is exceeded, the API returns HTTP 429 Too Many Requests. The response headers include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` (Unix timestamp when the limit resets).

## Endpoints

### List Data Sources

```
GET /v1/datasources
```

Returns all data sources in the workspace. Supports pagination via `?page=1&per_page=20`.

### Run a Query

```
POST /v1/queries/run
```

Request body:
```json
{
  "datasource_id": "ds_abc123",
  "sql": "SELECT * FROM orders WHERE created_at > '2024-01-01' LIMIT 100",
  "timeout_seconds": 30
}
```

The maximum query timeout is 120 seconds on Pro and 300 seconds on Enterprise. Free plan queries time out after 30 seconds. The maximum result set size is 10,000 rows for all plans; larger queries should use the export endpoint.

### Export Query Results

```
POST /v1/queries/export
```

Starts an async export job. Returns a `job_id`. Poll `GET /v1/jobs/{job_id}` for status. When status is `completed`, the response includes a `download_url` valid for 1 hour.

### Get Dashboard Snapshot

```
GET /v1/dashboards/{dashboard_id}/snapshot
```

Returns a PNG image of the current dashboard state. Width defaults to 1920px. Specify `?width=1280` to override.

## Error Codes

| HTTP Status | Code              | Meaning                              |
|-------------|-------------------|--------------------------------------|
| 400         | INVALID_REQUEST   | Malformed JSON or missing field      |
| 401         | UNAUTHORIZED      | Missing or invalid API key           |
| 403         | FORBIDDEN         | Key lacks permission for this action |
| 404         | NOT_FOUND         | Resource does not exist              |
| 422         | VALIDATION_ERROR  | Request valid but data fails checks  |
| 429         | RATE_LIMITED      | Rate limit exceeded (see headers)    |
| 500         | INTERNAL_ERROR    | Nexus Cloud server error             |
| 503         | SERVICE_UNAVAILABLE | Maintenance or outage              |

## Pagination

List endpoints return a `meta` object:
```json
{
  "data": [...],
  "meta": {
    "current_page": 1,
    "per_page": 20,
    "total_items": 87,
    "total_pages": 5
  }
}
```
