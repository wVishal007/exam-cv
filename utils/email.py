from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from config.settings import settings

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    pass


def _smtp_configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_FROM)


def send_email(*, to_email: str, subject: str, body: str, html_body: str | None = None) -> None:
    if not settings.EMAIL_ENABLED:
        _handle_dev_fallback(to_email=to_email, subject=subject, body=body, reason="EMAIL_ENABLED is false")
        return

    if not _smtp_configured():
        _handle_dev_fallback(to_email=to_email, subject=subject, body=body, reason="SMTP is not configured")
        return

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = to_email
    message["Subject"] = subject
    
    if html_body:
        message.set_content(body)  # plain text fallback
        message.add_alternative(html_body, subtype="html")
    else:
        message.set_content(body)

    try:
        if settings.SMTP_USE_SSL:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as server:
                _login_and_send(server, message)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as server:
                server.ehlo()
                if settings.SMTP_USE_TLS:
                    server.starttls()
                    server.ehlo()
                _login_and_send(server, message)
    except Exception as exc:
        logger.exception("Failed to send email")
        raise EmailDeliveryError("Unable to send email right now. Please try again later.") from exc


def _login_and_send(server: smtplib.SMTP, message: EmailMessage) -> None:
    if settings.SMTP_USER:
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
    server.send_message(message)


def _handle_dev_fallback(*, to_email: str, subject: str, body: str, reason: str) -> None:
    if settings.is_production or not settings.EMAIL_DEV_LOG_OTP:
        logger.warning("Email delivery skipped (%s) for %s", reason, to_email)
        raise EmailDeliveryError(
            "Email delivery is not configured. Set SMTP settings or enable EMAIL_ENABLED."
        )

    logger.warning("DEV EMAIL FALLBACK (%s)\\nTo: %s\\nSubject: %s\\n%s", reason, to_email, subject, body)


_OTP_HTML_TEMPLATE = '<!DOCTYPE html><html><head>    <meta charset="utf-8">    <meta name="viewport" content="width=device-width, initial-scale=1.0"></head><body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, \'Helvetica Neue\', Arial, sans-serif; background-color: #f4f4f4;">    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width: 600px; margin: 0px auto; padding: 40px 20px;">        <tr>            <td style="background-color: #ffffff; border-radius: 12px; padding: 40px; box-shadow: 0 2px 8px rgba(0,0,0,0.08);">                <table role="presentation" width="100%" cellspacing="0" cellpadding="0">                    <tr>                        <td style="text-align: center; padding-bottom: 24px; border-bottom: 1px solid #eaeaea;">                            <h1 style="margin: 0; font-size: 24px; font-weight: 600; color: #1a1a2e; letter-spacing: -0.02em;">{app_name}</h1>                        </td>                    </tr>                </table>                <table role="presentation" width="100%" cellspacing="0" cellpadding="0">                    <tr>                        <td style="padding: 32px 0;">                            <h2 style="margin: 0 0 16px; font-size: 22px; font-weight: 600; color: #1a1a2e;">{purpose_label}</h2>                            <p style="margin: 0 0 24px; font-size: 16px; line-height: 1.6; color: #4a4a5a;">                                Use the code below to complete your verification. This code will expire in <strong>{expires_minutes} minutes</strong>.                            </p>                            <table role="presentation" width="100%" cellspacing="0" cellpadding="0">                                <tr>                                    <td style="text-align: center;">                                        <div style="display: inline-block; background: #f8f9fa; border: 2px dashed #2f7a5e; border-radius: 10px; padding: 20px 40px;">                                            <span style="font-family: \'SF Mono\', \'Monaco\', \'Inconsolata\', \'Fira Mono\', \'Droid Sans Mono\', monospace; font-size: 32px; font-weight: 700; color: #1a1a2e; letter-spacing: 8px;">{otp}</span>                                        </div>                                    </td>                                </tr>                            </table>                            <p style="margin: 24px 0 0; font-size: 14px; line-height: 1.5; color: #6a6a7a;">                                If you did not request this, you can safely ignore this email.                            </p>                        </td>                    </tr>                </table>                <table role="presentation" width="100%" cellspacing="0" cellpadding="0">                    <tr>                        <td style="padding-top: 24px; border-top: 1px solid #eaeaea;">                            <p style="margin: 0; font-size: 12px; line-height: 1.5; color: #9a9a9a; text-align: center;">                                This is an automated message from {app_name}. Please do not reply to this email.                            </p>                        </td>                    </tr>                </table>            </td>        </tr>    </table></body></html>'


def _render_otp_html(*, purpose_label: str, otp: str, expires_minutes: int, app_name: str) -> str:
    return _OTP_HTML_TEMPLATE.format(
        purpose_label=purpose_label,
        otp=otp,
        expires_minutes=expires_minutes,
        app_name=app_name,
    )


def _render_otp_text(*, purpose_label: str, otp: str, expires_minutes: int) -> str:
    return (
        f"Your {purpose_label.lower()} code is: {otp}\\n\\n"
        f"This code expires in {expires_minutes} minutes.\\n"
        "If you did not request this, you can ignore this email."
    )


def send_otp_email(*, to_email: str, purpose: str, otp: str, expires_minutes: int) -> None:
    purpose_labels = {
        "email_verify": "Email verification",
        "password_reset": "Password reset",
    }
    purpose_label = purpose_labels.get(purpose, "Authentication")
    subject = f"{purpose_label} code"
    
    text_body = _render_otp_text(purpose_label=purpose_label, otp=otp, expires_minutes=expires_minutes)
    html_body = _render_otp_html(
        purpose_label=purpose_label,
        otp=otp,
        expires_minutes=expires_minutes,
        app_name=settings.APP_NAME,
    )
    
    send_email(to_email=to_email, subject=subject, body=text_body, html_body=html_body)