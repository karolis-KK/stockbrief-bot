import smtplib
import ssl
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from pydantic import SecretStr

class DeliveryError(Exception):
    """The message was not submitted."""

class DeliveryUnconfirmed(DeliveryError):
    """The connection failed after submission began. Retrying could duplicate mail."""

def compose_message(
    sender: Address, recipient: Address, subject: str, text: str, html: str,
) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=sender.domain)
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    return message

def send_gmail(message: EmailMessage, password: SecretStr) -> None:
    
    # Establish SMTP connection (port 465)
    submitting = False
    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com", 465, timeout=20, context=ssl.create_default_context(),
        ) as smtp:
            # Auth
            smtp.login(message["From"].addresses[0].addr_spec, password.get_secret_value())
            submitting = True

            # Send
            smtp.send_message(message)

    except smtplib.SMTPAuthenticationError:
        raise DeliveryError("Gmail rejected the login. Check your address and app password.") from None
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError):
        raise DeliveryError("Gmail rejected the message. Check the address and sending limits.") from None
    except OSError:
        if submitting:
            raise DeliveryUnconfirmed("Delivery uncertain. Check Gmail Sent before retrying.") from None
        raise DeliveryError("Could not connect or sign in to Gmail.") from None
