"""Upload and remove generated resume preview images.

Importing the config module applies the credentials once at process start.
"""

import cloudinary.uploader

from config.cloudinary import configure_cloudinary

configure_cloudinary()


def upload_resume_preview(*, image_path: str, public_id: str) -> str:
    """Upload one preview under a unique public id and return its secure URL."""
    result = cloudinary.uploader.upload(
        image_path,
        folder="resume-previews",
        public_id=public_id,
        resource_type="image",
        overwrite=False,
    )
    return result["secure_url"]


def delete_resume_preview(public_id: str) -> None:
    """Remove an uploaded preview when its database write cannot be completed."""
    cloudinary.uploader.destroy(public_id, resource_type="image")
