"""Upload names must fit the stored filename and storage key columns."""

import pytest

from services.errors.file import BlockedFileExtensionError
from services.file_service import FileService
from services.file_upload_policy import FileUploadPolicy

_TENANT_ID = "11111111-1111-1111-1111-111111111111"
_FILE_ID = "22222222-2222-2222-2222-222222222222"


def _policy() -> FileUploadPolicy:
    return FileUploadPolicy(
        file_size_limit_mib=15,
        image_size_limit_mib=10,
        video_size_limit_mib=100,
        audio_size_limit_mib=50,
        blocked_extensions=frozenset({"exe"}),
    )


def test_long_extension_fits_the_storage_key_and_filename_column() -> None:
    filename = "report." + ("x" * 180)

    stored_name, extension = _policy().prepare_upload(
        filename=filename,
        size=4,
        allowed_extensions=None,
        default_file_size_limit=None,
    )
    key = f"upload_files/{_TENANT_ID}/{_FILE_ID}.{extension}"

    assert extension == "x" * 168
    assert stored_name == "report." + extension
    assert len(stored_name) <= 255
    assert len(key) <= 255
    assert stored_name.endswith("." + extension)


def test_long_name_with_a_suffix_stays_within_the_filename_column() -> None:
    filename = ("a" * 200) + "." + ("b" * 60)

    stored_name, extension = _policy().prepare_upload(
        filename=filename,
        size=4,
        allowed_extensions=None,
        default_file_size_limit=None,
    )

    assert extension == "b" * 60
    assert stored_name.endswith("." + extension)
    assert len(stored_name) <= 255


def test_long_name_without_a_suffix_does_not_gain_a_trailing_dot() -> None:
    stored_name, extension = _policy().prepare_upload(
        filename="a" * 210,
        size=1,
        allowed_extensions=None,
        default_file_size_limit=None,
    )

    assert extension == ""
    assert stored_name == "a" * 200


def test_blocked_extension_is_still_rejected() -> None:
    with pytest.raises(BlockedFileExtensionError):
        _policy().prepare_upload(
            filename="program.EXE",
            size=1,
            allowed_extensions=None,
            default_file_size_limit=None,
        )


def test_reserved_upload_key_uses_the_bounded_suffix() -> None:
    filename = "notes." + ("z" * 180)

    key = FileService.reserved_upload_key(tenant_id=_TENANT_ID, file_id=_FILE_ID, filename=filename)

    assert len(key) <= 255
    assert key == f"upload_files/{_TENANT_ID}/{_FILE_ID}.{'z' * 168}"
