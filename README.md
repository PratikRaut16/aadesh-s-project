# SplitSaathi

Monolithic Django expense-sharing application with authentication, group management, invite-code joining, expense tracking, equal splits, receipt uploads, profile settings, balances, and settlement suggestions.

## Local Development

```bash
python3 -m pip install -r requirements.txt
python3 manage.py migrate
python3 manage.py runserver
```

Open `http://127.0.0.1:8000/`.

## Production Setup

1. Copy the environment template and fill real values.

```bash
cp .env.example .env
```

Required production variables:

```bash
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=your-long-random-secret
DJANGO_ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
```

2. Install dependencies and prepare the app.

```bash
python3 -m pip install -r requirements.txt
python3 manage.py migrate
python3 manage.py collectstatic --noinput
python3 manage.py check --deploy
```

3. Run with Gunicorn behind Nginx, Caddy, Apache, or your hosting platform.

```bash
gunicorn expense_splitter.wsgi:application --bind 0.0.0.0:8000
```

For platforms that read a `Procfile`, the project already includes:

```bash
web: gunicorn expense_splitter.wsgi:application
```

## Static And Media Files

Static files are served by WhiteNoise after `collectstatic`.

Uploaded profile pictures and receipts go to `DJANGO_MEDIA_ROOT`. In production, serve that directory through your web server or object storage. Do not commit `media/`, `staticfiles/`, `.env`, or `db.sqlite3`.

## Verify

```bash
python3 manage.py check
python3 manage.py test
```
