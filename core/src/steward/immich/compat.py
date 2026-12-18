# SPDX-License-Identifier: AGPL-3.0-or-later
"""Supported Immich versions and the API key permissions the app needs."""

from steward.immich.models import ServerVersion

SUPPORTED_MAJOR_VERSIONS = frozenset({3, 4})

REQUIRED_PERMISSIONS = frozenset(
    {
        "user.read",  # who owns the key
        "asset.read",  # asset list, EXIF, search
        "asset.view",  # thumbnails and previews
        "asset.update",  # writing coordinates
        "album.read",  # album filter
        "tag.read",  # tag for estimated coordinates
        "tag.create",
        "tag.asset",
    }
)

# Used when granted: asset.download shows originals in full size in the photo viewer, downloads
# them and reads the date of a photo Immich may have moved in time (D-322); the
# asset.edit ones save a photo rotated in the app to Immich; the album ones change albums.
EDIT_PERMISSIONS = ("asset.edit.get", "asset.edit.create", "asset.edit.delete")
# What each change of albums needs (D-233).
ALBUM_PERMISSIONS = {
    "add": "albumAsset.create",
    "remove": "albumAsset.delete",
    "create": "album.create",
    "rename": "album.update",
    "delete": "album.delete",
}
# Who shares their photos with the user: their photos with a location become suggestions (D-269).
PARTNER_PERMISSION = "partner.read"
# Which photos are stacked in Immich: the gallery can filter by it.
STACK_PERMISSION = "stack.read"
OPTIONAL_PERMISSIONS = frozenset(
    {
        "asset.download",
        PARTNER_PERMISSION,
        STACK_PERMISSION,
        *EDIT_PERMISSIONS,
        *ALBUM_PERMISSIONS.values(),
    }
)

# Immich lets a key be created with every permission at once.
ALL_PERMISSIONS = "all"


def is_supported(version: ServerVersion) -> bool:
    return version.major in SUPPORTED_MAJOR_VERSIONS


def has_permission(granted: list[str], permission: str) -> bool:
    return ALL_PERMISSIONS in granted or permission in granted


def missing_permissions(granted: list[str]) -> list[str]:
    if ALL_PERMISSIONS in granted:
        return []
    return sorted(REQUIRED_PERMISSIONS - set(granted))
