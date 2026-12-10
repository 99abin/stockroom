# REST API

Base path: `/api`. JSON request/response bodies unless specified. Authentication: `Authorization: Bearer <token>`. No cookie authentication or CORS is enabled. Keep tokens out of URLs, screenshots, and commits. Prices use USD and are returned as decimal strings. Timestamps use UTC.

| Method | Endpoint | Auth | Success |
| --- | --- | --- | --- |
| POST | `/auth/register` | No | 201 `{user}` |
| POST | `/auth/login` | No | 200 `{token, expires_in, user}` |
| GET | `/auth/me` | Yes | 200 `{user}` |
| POST | `/auth/logout` | Yes | 204 |
| GET | `/products` | Yes | 200 `{products, total, page, pages}` |
| POST | `/products` | Yes | 201 `{product}` |
| GET | `/products/{id}` | Yes | 200 `{product}` |
| PATCH | `/products/{id}` | Yes | 200 `{product}` |
| DELETE | `/products/{id}` | Yes | 204 |
| POST | `/products/{id}/image` | Yes | 200 `{product}`; multipart field `image` |
| GET | `/products/{id}/image` | Yes | 200 JPEG image bytes |
| DELETE | `/products/{id}/image` | Yes | 204 |
| GET | `/dashboard` | Yes | 200 summary totals and categories |
| GET | `/activity` | Yes | 200 `{activity}`; latest 30 records |
| GET | `/health/live` | No | 200; process is serving (outside `/api`) |
| GET | `/health/ready` | No | 200; database query succeeded (outside `/api`) |

`/health/ready` does not test S3, CloudWatch, or schema presence. Verify those with actual operations. It returns 503 when its database query fails.

## Registration and login

```json
{"name":"Student","email":"student@example.com","password":"<your 12–128 character password>"}
```

For login omit `name`. A successful login returns a randomly generated opaque token valid for eight hours. Each logout invalidates only that token. Repeated login failures are limited to 10/minute/IP; registration is limited to 10/hour/IP. Default application limit: 300 requests/minute/IP. Periodically run `python -m flask --app stockroom prune-sessions` to delete expired session rows.

## Product fields

```json
{
  "name": "Canvas tote bag",
  "sku": "BAG-001",
  "category": "Bags",
  "description": "Natural cotton, 12 oz",
  "quantity": 12,
  "reorder_level": 5,
  "price": "15.50"
}
```

Creation requires name (1–100 characters) and SKU (1–40 letters, digits, hyphens, underscores). SKU is stored uppercase and unique within one user's inventory. Category defaults to General (1–60 characters), description to empty (maximum 1000), quantity to 0, reorder level to 5, price to 0.00. Quantity and reorder level are integers 0–1000000. Prices are 0–9999999999.99 with at most two decimal places. PATCH accepts any nonempty subset. Unknown fields are rejected.

Responses also include `id`, `stock_status` (`healthy`, `low`, `out`), `has_image`, `created_at`, and `updated_at`. Out of stock means zero units. Low stock means positive units at or below the reorder level. Inventory value is the sum of quantity × unit price; it is not sales revenue.

List query parameters: `q` (literal case-insensitive name/SKU search), `category` (exact), `status` (`healthy`, `low`, `out`), `page` (default 1), `per_page` (default 50, capped at 100). Results sort by last update and ID descending. The dashboard is for the whole inventory; filters apply only to the table.

## Example requests

Use Postman to register/login with your own password. For curl, set a local environment variable `TOKEN` from the login response without saving it to a tracked file. These examples assume a local server. For AWS, use the EC2 HTTPS endpoint and the certificate trust setup in DEPLOYMENT.md.

```bash
curl http://127.0.0.1:5080/health/ready
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:5080/api/products
curl -X POST http://127.0.0.1:5080/api/products \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Canvas tote bag","sku":"BAG-001","quantity":12,"price":"15.50"}'
curl -X PATCH http://127.0.0.1:5080/api/products/1 \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"quantity":3}'
curl -X POST http://127.0.0.1:5080/api/products/1/image \
  -H "Authorization: Bearer $TOKEN" -F 'image=@/path/to/product.png'
curl -X DELETE -H "Authorization: Bearer $TOKEN" http://127.0.0.1:5080/api/products/1
```

Use the actual returned product ID instead of assuming it is 1.

## Errors

JSON errors have an `error` message, with a request ID where available. Every application response has `X-Request-ID`. Status codes: 400 invalid input, 401 missing/invalid/expired/revoked token, 404 missing resource **or another user's resource**, 409 duplicate email/SKU, 413 upload too large, 415 non-JSON request where JSON is required, 429 request limit, 503 database/image service unavailable, 500 unexpected failure. A reverse-proxy error such as nginx 502/413 may be HTML rather than application JSON.
