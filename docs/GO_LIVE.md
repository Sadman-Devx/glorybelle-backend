# GLORYBELLE — go-live steps (in order)

1. **Server**: web (gunicorn), Postgres, Redis, Celery worker AND Celery beat (see docker-compose.yml).
2. **Backend `.env`**: SECRET_KEY, DEBUG=False, ALLOWED_HOSTS, DATABASE_URL, REDIS_URL, FRONTEND_URL (public https URL),
   CORS_ALLOWED_ORIGINS (exact https storefront origin), NUM_PROXIES, STRIPE_*, SENDGRID_API_KEY, EMAIL_* (SMTP),
   DEFAULT_FROM_EMAIL, ENQUIRY_NOTIFICATION_EMAIL, FATTURA24_*, media storage (Cloudinary or S3/R2), SENTRY_DSN.
3. `python manage.py migrate` then `python manage.py check --deploy` — fix every error.
4. **Frontend env (build time)**: NEXT_PUBLIC_API_URL, NEXT_PUBLIC_SITE_URL (real domain), NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY,
   NEXT_PUBLIC_MEDIA_BASE_URL, ADMIN_SESSION_SECRET, ADMIN_API_INTERNAL_URL, ADMIN_MEDIA_UPLOAD_ORIGIN. Then `npm run build`.
5. **Stripe**: webhook https://<api>/api/webhooks/stripe/ with payment_intent.succeeded + payment_intent.payment_failed.
6. **Test order with Stripe TEST keys first** (card 4242 4242 4242 4242): order becomes paid, stock drops, confirmation
   e-mail arrives, invoice row appears. Then a declined card (4000 0000 0000 0002).
7. Send a test withdrawal at /recesso: receipt e-mail must arrive.
8. **Admin panel → Contenuti**: real phone, WhatsApp number, company details (P.IVA, REA, PEC…), review the
   Condizioni di vendita text with a lawyer, shipping/returns text (30-day return, free shipping must be true).
9. Only then switch to live Stripe keys (publishable key needs a rebuild of the frontend).
