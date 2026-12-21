# Receiving contact-form messages by e-mail

Goal: every message sent from the site's contact form is **saved in the admin panel** and **also delivered to your inbox**, with "Reply" going straight to the visitor.

## Step 1 – Choose a mailbox for the club

| Option | Address | Cost | Notes |
|---|---|---|---|
| **A. Domain mailbox (recommended)** | contact@avgvolley.ch | Free to a few CHF per month | Looks professional. Providers: Infomaniak (Swiss), Zoho Mail (free plan), Google Workspace, Proton. |
| B. Free forwarding + Gmail | contact@avgvolley.ch → your Gmail | Free | Services like ImprovMX forward the mail; sending is done through Gmail. |
| C. Gmail only | yourname@gmail.com | Free | Quickest test. Needs a Google "App password" (requires 2-step verification). |

## Step 2 – DNS records (at the registrar / DNS provider for avgvolley.ch)
Your mail provider gives you the exact values; you add them as DNS records:

| Type | Name | Purpose |
|---|---|---|
| MX | @ | Tells the internet where mail for @avgvolley.ch goes |
| TXT (SPF) | @ | Lists who may send mail for the domain, e.g. `v=spf1 include:<provider> ~all` |
| TXT / CNAME (DKIM) | provided by the host | Signs mail so it isn't marked as spam |
| TXT (DMARC) | _dmarc | Policy, e.g. `v=DMARC1; p=quarantine; rua=mailto:contact@avgvolley.ch` |

Do **not** change the existing A records for avgvolley.ch and panel.avgvolley.ch. Only add mail records. Changes can take up to a few hours.

## Step 3 – Django settings
Put secrets in the server's `.env` file, **never in Git**:

```env
EMAIL_HOST=smtp.<provider>.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=contact@avgvolley.ch
EMAIL_HOST_PASSWORD=<app password from the provider>
DEFAULT_FROM_EMAIL=Afghan Volleyball Genève <contact@avgvolley.ch>
CONTACT_RECIPIENTS=contact@avgvolley.ch,your.personal@email
```

```python
# settings.py
import os
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ["EMAIL_HOST"]
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", 587))
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True") == "True"
EMAIL_HOST_USER = os.environ["EMAIL_HOST_USER"]
EMAIL_HOST_PASSWORD = os.environ["EMAIL_HOST_PASSWORD"]
DEFAULT_FROM_EMAIL = os.environ["DEFAULT_FROM_EMAIL"]
SERVER_EMAIL = DEFAULT_FROM_EMAIL
CONTACT_RECIPIENTS = os.environ["CONTACT_RECIPIENTS"].split(",")
```

## Step 4 – Send the message when the form is submitted

```python
# views.py (inside the contact form view, after form.is_valid())
from django.conf import settings
from django.core.mail import EmailMessage

msg = form.save()  # keep a copy in the admin panel
email = EmailMessage(
    subject=f"[AVG site] {msg.subject} – {msg.name}",
    body=f"From: {msg.name} <{msg.email}>\n\n{msg.message}",
    from_email=settings.DEFAULT_FROM_EMAIL,   # must be your own domain/address
    to=settings.CONTACT_RECIPIENTS,
    reply_to=[msg.email],                     # "Reply" goes to the visitor
)
email.send(fail_silently=False)
```

Tips:
- Send in the background (e.g. with a simple task queue or `threading`) so the page stays fast, or at least catch errors so the visitor still sees a confirmation and the message is saved.
- Add a honeypot field and a rate limit (e.g. `django-ratelimit`) to stop spam.
- Optional: send the visitor an automatic confirmation e-mail in their chosen language.

## Step 5 – Test
```bash
python manage.py shell -c "from django.core.mail import send_mail; send_mail('Test AVG', 'It works', None, ['your.personal@email'])"
```
If it fails:
- Some cloud hosts block outgoing mail ports on new servers. Hetzner Cloud blocks ports 25 and 465 by default; port **587** with TLS usually works. If not, ask Hetzner support to unblock it, or use a mail-sending service (Brevo, Mailgun, Postmark) over its HTTP API.
- Check the mail lands in the inbox, not spam. If it goes to spam, check SPF/DKIM/DMARC with mail-tester.com.
