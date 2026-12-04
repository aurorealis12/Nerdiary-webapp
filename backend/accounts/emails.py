import logging
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)


def build_password_reset_link(user):
    """Link to the frontend page; the token stops working once the password changes."""
    query = urlencode({
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user),
    })
    return f"{settings.FRONTEND_URL.rstrip('/')}/reset-hasla?{query}"


def send_password_reset_email(user):
    """Never raises: a mail error must not reveal whether the address has an account."""
    link = build_password_reset_link(user)
    hours = settings.PASSWORD_RESET_TIMEOUT // 3600
    body = (
        f"Cześć {user.username}!\n\n"
        "Ktoś poprosił o zresetowanie hasła do Twojego konta w Nerdiary. "
        "Aby ustawić nowe hasło, otwórz ten link:\n\n"
        f"{link}\n\n"
        f"Link działa tylko raz i wygasa po {hours} h. "
        "Jeśli to nie Ty, zignoruj tę wiadomość - Twoje hasło się nie zmieni.\n\n"
        "Zespół Nerdiary\n"
    )
    try:
        send_mail(
            "Nerdiary - reset hasła",
            body,
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )
    except Exception:
        logger.exception("Could not send the password reset email to user %s", user.pk)
