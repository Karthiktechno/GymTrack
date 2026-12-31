# GymTrack

GymTrack is a Django multi-gym management application with separate platform-owner, gym coach, and gym member experiences.

## Features

- Public gym registration with email or SMS OTP
- Platform-owner gym approval, rejection, suspension, and reactivation
- Coach and member authentication
- Member registration and activation
- Membership plans and partial payment tracking
- Attendance, weight history, dashboards, and notifications
- SQLite development database
- PostgreSQL support through `DATABASE_URL`
- Gmail SMTP and MSG91 configuration
- HTTPS local development support

## Prerequisites

- Windows 10 or 11
- Python 3.12 or later
- PowerShell

## Windows PowerShell setup

Open PowerShell in the project directory:

```powershell
cd C:\Users\karth\Downloads\GymTrack
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
```

Create the platform-owner account:

```powershell
python manage.py createsuperuser
```

## Run over HTTPS

Local development must use Uvicorn with a local self-signed TLS certificate.
The server listens for HTTPS only; plaintext HTTP connections are rejected.
Session and CSRF cookies are marked secure, and Django redirects insecure
requests to HTTPS when they reach the application.

The certificate files must be stored in:

```text
.certificates\cert.pem
.certificates\key.pem
```

Start the HTTPS server:

```powershell
python -m uvicorn config.asgi:application `
  --host 127.0.0.1 `
  --port 8443 `
  --ssl-certfile .certificates\cert.pem `
  --ssl-keyfile .certificates\key.pem
```

Open:

- Homepage: https://127.0.0.1:8443/
- Gym registration: https://127.0.0.1:8443/register/gym/
- Sign in: https://127.0.0.1:8443/login/

Open the application only at the HTTPS URLs above. Keep Uvicorn running while
using GymTrack. Browser certificate trust is only required for local development.

## Environment configuration

Copy `.env.example` to `.env`, then configure the required values.

```text
SECRET_KEY=replace-with-a-long-random-secret
DEBUG=True
OTP_DEVELOPMENT_MODE=False
ALLOWED_HOSTS=127.0.0.1,localhost
DATABASE_URL=
```

Gmail SMTP:

```text
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-address@gmail.com
EMAIL_HOST_PASSWORD=your-16-character-google-app-password
DEFAULT_FROM_EMAIL=GymTrack <your-address@gmail.com>
```

Use a Google App Password, not your regular Google account password. In Google account security, enable 2-Step Verification and create an App Password for GymTrack. Set `EMAIL_HOST_USER` and `DEFAULT_FROM_EMAIL` to the sending Gmail account. Keep the App Password in `.env`, not in source control.

MSG91:

```text
MSG91_AUTHKEY=
MSG91_OTP_TEMPLATE_ID=
```

Never put real credentials in source files or commit `.env`.

## OTP delivery modes

OTP delivery is controlled by `OTP_DEVELOPMENT_MODE`, independently of Django's `DEBUG` setting:

- `OTP_DEVELOPMENT_MODE=False` (default): send email OTPs using the Gmail SMTP settings above. This works with `DEBUG=True` for local development too. SMS OTP uses MSG91.
- `OTP_DEVELOPMENT_MODE=True`: print OTPs to the development terminal instead of sending them. Do not use this mode in production.

With real email delivery enabled, GymTrack does not print OTP values. If Gmail rejects delivery, the page displays a clear SMTP configuration/delivery error; check that the Gmail address and App Password are correct and that SMTP is available.

## Gym approval workflow

1. Register a gym at `/register/gym/`.
2. Complete OTP verification.
3. Sign in to Django admin or platform dashboard as the superuser.
4. Approve the pending gym.
5. The gym coach can then sign in and manage its members.

Duplicate email or mobile accounts are rejected before gym or coach records are created. A user should receive a clear error instead of an internal database error.

## Static files

Collect static assets before an HTTPS or production deployment:

```powershell
python manage.py collectstatic --noinput
```

## Deploy to Render

1. Push this project to its own GitHub repository. Do not upload `.env`, local
   database files, virtual environments, or `.certificates`.
2. Create a Render PostgreSQL database and a Python web service connected to
   the repository.
3. Set the build command to:

   ```text
   pip install -r requirements.txt && python manage.py collectstatic --no-input
   ```

4. Set the start command to:

   ```text
   python -m uvicorn config.asgi:application --host 0.0.0.0 --port $PORT
   ```

5. Add these environment variables in the Render dashboard. Use the
   PostgreSQL database's internal connection string for `DATABASE_URL`, and
   generate a new secret for `SECRET_KEY`.

   ```text
   DEBUG=False
   OTP_DEVELOPMENT_MODE=False
   DATABASE_URL=<Render PostgreSQL internal connection string>
   SECRET_KEY=<new generated secret>
   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   EMAIL_HOST=smtp.gmail.com
   EMAIL_PORT=587
   EMAIL_USE_TLS=True
   EMAIL_HOST_USER=<sending Gmail address>
   EMAIL_HOST_PASSWORD=<Google App Password>
   DEFAULT_FROM_EMAIL=GymTrack <sending Gmail address>
   ```

   Render supplies `RENDER_EXTERNAL_HOSTNAME`; GymTrack uses it for allowed
   hosts, HTTPS CSRF origins, and the trusted HTTPS proxy header. If you add a
   custom domain, include its hostname in `ALLOWED_HOSTS` and its HTTPS origin
   in `CSRF_TRUSTED_ORIGINS`.

6. After the database and service are available, run
   `python manage.py migrate --noinput` in the Render shell, then create the
   platform-owner account with `python manage.py createsuperuser`.
7. Keep all real credentials in Render's environment settings, never in
   GitHub or a committed `.env` file.

## Deploy to Vercel with Neon

Vercel's native Django runtime detects `manage.py`, loads the existing
`config.wsgi.application`, runs `collectstatic`, and serves collected static
assets through its CDN. No custom runtime, adapter, or `vercel.json` is
required. Keep `STATIC_ROOT`, the manifest-based static storage, and WhiteNoise
middleware configured as they are.

1. Import the GymTrack GitHub repository into Vercel and enable Vercel system
   environment variables for the project.
2. Create or connect a Neon PostgreSQL database. Set `DATABASE_URL` to the
   Neon pooled connection string and ensure it includes `sslmode=require`.
   GymTrack refuses to start in production without PostgreSQL; it never falls
   back to the local SQLite database when `DEBUG=False`.
3. Set these environment variables for Production and Preview in Vercel. Keep
   secret values in Vercel's Environment Variables settings, not in Git:

   ```text
   DEBUG=False
   SECRET_KEY=<new, unique Django secret key>
   DATABASE_URL=<Neon pooled PostgreSQL connection string>
   OTP_DEVELOPMENT_MODE=False
   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   EMAIL_HOST=smtp.gmail.com
   EMAIL_PORT=587
   EMAIL_USE_TLS=True
   EMAIL_HOST_USER=<sending Gmail address>
   EMAIL_HOST_PASSWORD=<Google App Password>
   DEFAULT_FROM_EMAIL=GymTrack <sending Gmail address>
   ```

   Vercel's `VERCEL_URL`, `VERCEL_BRANCH_URL`, and
   `VERCEL_PROJECT_PRODUCTION_URL` are added to `ALLOWED_HOSTS` and HTTPS
   `CSRF_TRUSTED_ORIGINS` automatically. Add any custom domain to both
   `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` as appropriate. GymTrack trusts
   Vercel's `X-Forwarded-Proto` header so HTTPS redirects and secure cookies
   work behind its TLS proxy.
4. Use Vercel's native Django build and start configuration; no custom build
   command is needed. After Neon is connected, run `python manage.py migrate
   --noinput` against the production environment, then create the platform
   owner with `python manage.py createsuperuser`.
5. Verify the deployed HTTPS site, Gmail OTP delivery, and database
   connectivity. Use the same SMTP settings in Preview only if preview
   deployments should send real email.

Do not use the local `db.sqlite3` file as a deployment database, and do not
commit `.env`, `.env.local`, Neon connection strings, Gmail App Passwords, or
the Django secret key.

## Testing

Run Django checks and tests:

```powershell
python manage.py check
python manage.py test accounts -v 2
python manage.py makemigrations --check
```

The account tests cover email delivery selection with `DEBUG=True`, terminal OTP mode, and SMTP authentication failures. To verify actual Gmail delivery, configure `.env` and submit a gym registration with an email address you can access. The OTP is delivered to that address and is not printed when `OTP_DEVELOPMENT_MODE=False`.

## Production

Before a real deployment:

- Set `DEBUG=False`.
- Generate a strong `SECRET_KEY`.
- Set `ALLOWED_HOSTS` to the deployed domain.
- Set `DATABASE_URL` to PostgreSQL.
- Configure HTTPS and trusted TLS certificates.
- Enable real Gmail SMTP credentials or a production email provider.
- Configure MSG91 credentials.
- Set secure HTTPS cookies and redirect settings.
- Collect static files and serve them through a production web server or CDN.
