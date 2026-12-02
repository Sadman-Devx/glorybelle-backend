# GLORYBELLE — release notes

Everything that changed since the original code base, grouped by what an operator has to know.
Companion document: [`DEPLOYMENT_CHECKLIST.md`](DEPLOYMENT_CHECKLIST.md).

## 1. Before you deploy

### Environment variables
| Variable | Default | Meaning |
|---|---|---|
| `NUM_PROXIES` | `0` | Reverse-proxy hops in front of Django (direct 0, nginx 1, Cloudflare+nginx 2). **Set it correctly in production**, otherwise every customer shares one rate-limit bucket (or a spoofed `X-Forwarded-For` escapes it). |
| `ORDER_PENDING_EXPIRY_MINUTES` | `60` | Unpaid pending orders older than this are cancelled (PaymentIntent cancelled first). |
| `NEWSLETTER_CONFIRMATION_COOLDOWN_MINUTES` | `15` | Minimum gap between confirmation e-mails for one address. |
| `STRIPE_TIMEOUT_SECONDS` / `STRIPE_MAX_NETWORK_RETRIES` | `10` / `2` | Bounded Stripe calls (SDK default would be 80 s, no retry). |
| `FIRST_PURCHASE_DISCOUNT_PERCENT` / `..._MIN_SUBTOTAL` | `10` / `0` | Welcome discount tuning. |
| `SENTRY_DSN` | *(empty)* | The example no longer ships a fake DSN. Set only in production. |

Frontend (`.env.example` is now in the repo): `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` (**baked in at build
time**), `ADMIN_SESSION_SECRET`, `ADMIN_API_INTERNAL_URL`.

### Migrations (run `python manage.py migrate`)
| Migration | What it does |
|---|---|
| `orders.0007_order_discount_product_name` | which product received the welcome discount |
| `cart.0002_stockreservation_order` | reservations are linked to the order that consumed them |
| `orders.0008_historicalorder_cart_order_cart` | the cart an order was created from (idempotent checkout) |
| `newsletter.0002_…confirmation…` | double opt-in fields; **existing active subscribers are grandfathered as confirmed** |

### Dependencies — rebuild images
`redis>=6.1,<7` is required (kombu 5.7 refuses older redis-py: every Celery task would fail). Docker:
`docker compose build --no-cache backend celery_worker celery_beat`. **Celery worker and beat must both run.**

### Then
`python manage.py check --deploy` must show no `glorybelle.E…` errors (see the checklist for every id).

## 2. Behaviour changes
* **Welcome discount**: 10% off **one** product (one unit of the most expensive item), automatic for signed-in customers with no
  completed order, **no expiry**; the cart API returns `discount` + `total_after_discount`, identical to what checkout charges.
* **Guest cart** is identified by the `X-Cart-Token` header (random token in localStorage), not by a cookie — works when the
  storefront and the API are on different domains and with third-party cookies blocked.
* **Checkout**: idempotent (same cart + same data → same order, one PaymentIntent), serialised per cart, bad input is a 4xx, Stripe
  outage is `503 payment_unavailable` (never an HTML 500), Stripe calls have timeouts. A customer holds at most one open discounted order.
* **Webhooks**: unknown PaymentIntent → 500 so Stripe retries (event not recorded); duplicate delivery under a new event id does not
  deduct stock twice; a late `payment_failed` cannot cancel a paid order; a broker outage cannot turn a paid order into an error.
* **Pending orders** expire automatically (see above); reservations are released per order, and a reservation can no longer be released
  twice by the expiry task racing the webhook.
* **Newsletter**: double opt-in; every e-mail carries a signed unsubscribe link (+ `List-Unsubscribe`); a bare e-mail address can no
  longer unsubscribe anyone; one failing recipient no longer re-sends the batch to everybody.
* **Accounts**: login by e-mail *or* username, rate-limited (10/min per client IP), case-insensitive unique e-mail, profile birth-date rule,
  `first-purchase-discount` returns `percent` as the string `"10.00"`.
* **Sessions**: the storefront refreshes access tokens silently (single-flight across tabs); logout revokes the refresh token.
* **Admin API**: order endpoints accept the order **number** (`GB-…`) as well as the numeric id; the admin orders screens use the real
  routes/fields (`/transition/`, `body`, `created_after`, archive reason). Order e-mails HTML-escape customer-controlled text.
* `OPTIONS /api/docs/` is a clean 405 instead of a 500.

## 3. Rollback
1. Redeploy the previous image/commit. The new columns are additive (nullable / defaulted) so the old code keeps working on the new schema;
   **do not** reverse the migrations unless you must.
2. If you must: `python manage.py migrate newsletter 0001 && migrate orders 0006 && migrate cart 0001` (data in the new columns is lost).
3. The welcome-discount rule and guest-cart token are code-only; rolling back restores the previous behaviour with no data change.
4. Keep Celery worker and beat on the *same* version as the web processes.

## 4. Not verifiable in CI / the sandbox — check by hand
Real Stripe card + webhook delivery from the Stripe dashboard, real SendGrid delivery, Fattura24, S3/MinIO media upload, Safari/Firefox,
Docker image build, the production domains (cross-site cookies, CORS, `NUM_PROXIES`).
