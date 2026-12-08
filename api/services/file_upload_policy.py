"""Filename and size policy shared by file-upload entry points."""

import os
from dataclasses import dataclass

from configs import dify_config
from constants import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, VIDEO_EXTENSIONS
from services.errors.file import BlockedFileExtensionError, FileTooLargeError, UnsupportedFileTypeError

# ``UploadFile.name`` and ``UploadFile.key`` are varchar(255). The storage key is
# ``upload_files/{tenant_uuid}/{file_uuid}.{extension}`` (87 characters before the suffix).
_STORED_NAME_LIMIT = 255
_UPLOAD_NAME_LIMIT = 200
_STORAGE_KEY_FIXED_LENGTH = len("upload_files/") + 36 + 1 + 36 + 1
_MAX_EXTENSION_LENGTH = _STORED_NAME_LIMIT - _STORAGE_KEY_FIXED_LENGTH


@dataclass(frozen=True, slots=True)
class FileUploadPolicy:
    file_size_limit_mib: int
    image_size_limit_mib: int
    video_size_limit_mib: int
    audio_size_limit_mib: int
    blocked_extensions: frozenset[str]

    def size_limit(self, *, extension: str, default_file_size_limit: int | None = None) -> int:
        """Return bytes allowed; a non-media override of zero permits empty files only."""
        if extension in IMAGE_EXTENSIONS:
            limit = self.image_size_limit_mib
        elif extension in VIDEO_EXTENSIONS:
            limit = self.video_size_limit_mib
        elif extension in AUDIO_EXTENSIONS:
            limit = self.audio_size_limit_mib
        else:
            limit = self.file_size_limit_mib if default_file_size_limit is None else default_file_size_limit
        return limit * 1024 * 1024

    def prepare_upload(
        self,
        *,
        filename: str,
        size: int,
        allowed_extensions: frozenset[str] | None,
        default_file_size_limit: int | None,
    ) -> tuple[str, str]:
        """Validate before creating any database or storage artifact.

        Preconditions: ``filename`` is the display name and ``size`` is its byte length.
        ``allowed_extensions`` is an optional allow-list of lowercase suffixes; ``None``
        allows every suffix that is not blocked. Postconditions: the returned name is at
        most 255 characters and the returned extension fits an upload storage key. A name
        longer than 200 characters keeps the segment before the first dot, then the
        bounded suffix. Path separators raise ``ValueError``. Blocked, disallowed, and
        oversized files raise the existing file errors and leave storage untouched.
        """

        if any(separator in filename for separator in ("/", "\\")):
            raise ValueError("Filename contains invalid characters")
        raw_extension = os.path.splitext(filename)[1].lstrip(".").lower()
        extension = bounded_extension(filename)
        if len(filename) > _UPLOAD_NAME_LIMIT or extension != raw_extension:
            stem = filename.split(".")[0][:_UPLOAD_NAME_LIMIT]
            filename = f"{stem}.{extension}" if extension else stem[:_UPLOAD_NAME_LIMIT]
        if len(filename) > _STORED_NAME_LIMIT:
            if extension and len(extension) + 1 < _STORED_NAME_LIMIT:
                stem_budget = _STORED_NAME_LIMIT - len(extension) - 1
                stem = filename.split(".")[0][:stem_budget]
                filename = f"{stem}.{extension}" if stem else extension
            else:
                filename = filename[:_STORED_NAME_LIMIT]
        if extension and extension in self.blocked_extensions:
            raise BlockedFileExtensionError(f"File extension '.{extension}' is not allowed for security reasons")
        if allowed_extensions is not None and extension not in allowed_extensions:
            raise UnsupportedFileTypeError()
        if size > self.size_limit(extension=extension, default_file_size_limit=default_file_size_limit):
            raise FileTooLargeError()
        return filename, extension


def bounded_extension(filename: str) -> str:
    """Return the lowercase final suffix that fits in an upload storage key.

    Preconditions: ``filename`` is the caller-supplied display name. Postconditions: the
    result has no leading dot and is at most 168 characters, so
    ``upload_files/{tenant_uuid}/{file_uuid}.{extension}`` fits in 255 characters.
    A name with no suffix returns an empty string.
    """

    extension = os.path.splitext(filename)[1].lstrip(".").lower()
    return extension[:_MAX_EXTENSION_LENGTH]


def configured_file_upload_policy() -> FileUploadPolicy:
    """Read deployment limits for composition and existing upload-limit consumers."""
    return FileUploadPolicy(
        file_size_limit_mib=dify_config.UPLOAD_FILE_SIZE_LIMIT,
        image_size_limit_mib=dify_config.UPLOAD_IMAGE_FILE_SIZE_LIMIT,
        video_size_limit_mib=dify_config.UPLOAD_VIDEO_FILE_SIZE_LIMIT,
        audio_size_limit_mib=dify_config.UPLOAD_AUDIO_FILE_SIZE_LIMIT,
        blocked_extensions=frozenset(dify_config.UPLOAD_FILE_EXTENSION_BLACKLIST),
    )


def file_size_limit(*, extension: str, default_file_size_limit: int | None = None) -> int:
    return configured_file_upload_policy().size_limit(
        extension=extension,
        default_file_size_limit=default_file_size_limit,
    )


def is_file_size_within_limit(*, extension: str, file_size: int, default_file_size_limit: int | None = None) -> bool:
    return file_size <= file_size_limit(extension=extension, default_file_size_limit=default_file_size_limit)
