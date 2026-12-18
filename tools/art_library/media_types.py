"""Common file types and path identities shared by the portable library modules."""
import hashlib

IMAGE_TYPES={".png",".jpg",".jpeg",".webp"}


def unique_id(path):
    return hashlib.sha256(path.encode()).hexdigest()[:18]
