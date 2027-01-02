# app/config.py
from pydantic_settings import BaseSettings
from pathlib import Path
from typing import Optional

ENV_FILE = Path(__file__).parent / ".env"

class Settings(BaseSettings):
    # App
    APP_NAME: str = "MarineCatch Africa API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # Security
    SECRET_KEY: str = "marinecatch-dev-secret-change-in-production"

    # Database
    DATABASE_URL: str = "postgresql://marinecatch_user:devpassword123@localhost:5432/marinecatch_db"

    # M-Pesa
    MPESA_CONSUMER_KEY: str = ""
    MPESA_CONSUMER_SECRET: str = ""
    MPESA_SHORTCODE: str = "174379"
    MPESA_PASSKEY: str = ""
    MPESA_ENVIRONMENT: str = "sandbox"
    MPESA_CALLBACK_URL: str = "https://localhost/api/v1/payments/mpesa/callback"
    MPESA_B2C_SHORTCODE: str = "174379"
    MPESA_INITIATOR_NAME: str = "testapi"
    MPESA_SECURITY_CREDENTIAL: str = ""
    # KCB Buni API — bank transfer for large B2B payments
    # Architecture ready; credentials pending KCB partnership agreement
    KCB_ENVIRONMENT: str = "sandbox"
    KCB_CONSUMER_KEY: str = ""
    KCB_CONSUMER_SECRET: str = ""
    KCB_ACCOUNT_NUMBER: str = ""
    KCB_PAYBILL_NUMBER: str = ""
    KCB_CALLBACK_URL: str = "https://api.marinecatchafrica.com/api/v1/payments/kcb/callback"
    KCB_VALIDATION_URL: str = "https://api.marinecatchafrica.com/api/v1/payments/kcb/validate"
    KCB_CONFIRM_URL: str = "https://api.marinecatchafrica.com/api/v1/payments/kcb/confirm"
    # WhatsApp
    WHATSAPP_TOKEN:            str = ""
    WHATSAPP_PHONE_NUMBER_ID:  str = ""
    WHATSAPP_VERIFY_TOKEN:     str = "marinecatch_verify_2026"
    # Meta app secret: when set, webhook calls without a valid signature are refused
    WHATSAPP_APP_SECRET:       str = ""
    # Staff alerts for new buyer requests (see services/staff_alert.py)
    STAFF_ALERT_PHONES:             str = ""
    WHATSAPP_ALERT_TEMPLATE:        str = "new_buyer_request"
    WHATSAPP_ALERT_TEMPLATE_LANG:   str = "en"
    WHATSAPP_ORDER_TEMPLATE:        str = "order_status_update"
    WHATSAPP_DIGEST_TEMPLATE:       str = "overnight_requests_digest"
    WHATSAPP_API_VERSION:      str = "v19.0"
    # Anthropic AI
    ANTHROPIC_API_KEY: str = ""
    # Africa's Talking
    AT_API_KEY:        str = ""
    AT_USERNAME:       str = "sandbox"
    AT_USSD_SHORTCODE: str = "*384*71253#"

    # Media storage (catch photos, catalogue images) — S3-compatible
    # object storage (Cloudflare R2; AWS S3+CloudFront was planned
    # originally but blocked by an AWS account-verification hold, so
    # this points at R2 instead — same backend-controlled upload path,
    # same boto3 S3 API, just a different endpoint/credentials).
    # Backend-controlled upload: the same validate/resize path serves
    # HTML, React and WhatsApp. Originals are private; only medium/thumb
    # derivatives are served publicly, through the CDN base URL below.
    AWS_REGION:               str = "auto"  # R2 ignores region; "auto" is its convention
    MEDIA_BUCKET:             str = ""
    MEDIA_CDN_BASE_URL:       str = ""   # e.g. https://pub-xxxx.r2.dev or a custom domain
    MEDIA_S3_ENDPOINT_URL:    str = ""   # e.g. https://<account-id>.r2.cloudflarestorage.com — blank = real AWS S3
    MEDIA_S3_ACCESS_KEY_ID:   str = ""
    MEDIA_S3_SECRET_ACCESS_KEY: str = ""
    MAX_UPLOAD_MB:            int = 10

    # Pricing: which fee rule quotes and orders use.
    #   "legacy" = the two old fee engines, exactly as before (default)
    #   "new"    = the single rule in app/services/pricing_service.py
    # Flip with PRICING_FEE_MODEL=new in /home/ubuntu/.env, then restart.
    PRICING_FEE_MODEL:    str = "new"   # no longer used; kept so an old .env line is accepted

    # Pricing: what happens when a price is set below the cost floor.
    #   "off"     = no check
    #   "warn"    = allow it, log it, record it in pricing_audit, and
    #               return a price_warning in the response (default)
    #   "enforce" = block it, unless an admin gives an override_reason
    PRICING_ENFORCEMENT:  str = "warn"

    # Payment terms: orders up to POD_MAX_KES may be paid on delivery; larger
    # orders are paid up front. DEPOSIT_PERCENT is the share the team asks up
    # front on specially sourced or very large orders (shown in buyer chat).
    POD_MAX_KES:          int = 10000
    DEPOSIT_PERCENT:      int = 50

    class Config:
        env_file = str(ENV_FILE)
        env_file_encoding = "utf-8"

settings = Settings()