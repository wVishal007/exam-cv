"""Cloudinary SDK configuration sourced from the centralized settings."""

import cloudinary

from config.settings import settings


def configure_cloudinary() -> None:
    """Apply the configured credentials to the process-wide Cloudinary SDK."""
    if settings.CLOUDINARY_URL:
        cloudinary.config(cloudinary_url=settings.CLOUDINARY_URL)
        return

    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
        api_key=settings.CLOUDINARY_API_KEY,
        api_secret=settings.CLOUDINARY_API_SECRET,
    )


configure_cloudinary()
