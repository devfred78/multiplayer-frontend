"""Tests of the icon shown in the browser navigation bar.

The images are written in a temporary directory, so no test changes the
icons shipped with the project.
"""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import press
from nicegui.elements.upload_files import SmallFileUpload
from nicegui.testing.user import User
from PIL import Image

from multiplayer_frontend.assets import AssetLibrary
from multiplayer_frontend.avatar_upload import UploadedAvatar
from multiplayer_frontend.config import FrontendConfig
from multiplayer_frontend.constants import (
    DEFAULT_MAX_AVATAR_FILE_SIZE,
    IMAGES_URL_PREFIX,
    SITE_ICON_OUTPUT_SIZE,
    SITE_ICON_PRESETS,
    images_directory,
)
from multiplayer_frontend.exceptions import AvatarUploadError
from multiplayer_frontend.site_icon import (
    SITE_ICON_FORMATS,
    UPLOADED_SITE_ICON_NAME,
    SiteIconStore,
    is_valid_reference,
    normalize_site_icon,
    personal_reference,
    preset_reference,
    validate_site_icon,
)
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.ui.components import SiteIconPicker
from multiplayer_frontend.ui.image_crop import CropDialog

PROFILE_ID = "0f8fad5b-d9cb-469f-a165-70867728950e"


def image_bytes(
    image_format: str = "PNG", size: tuple[int, int] = (64, 48)
) -> bytes:
    """Builds the bytes of a small image.

    Args:
        image_format (str): The format of the image. Defaults to `"PNG"`.
        size (tuple[int, int]): Its dimensions. Defaults to 64 by 48 pixels.

    Returns:
        bytes: The encoded image.
    """
    buffer = io.BytesIO()
    Image.new("RGB", size, (110, 130, 150)).save(buffer, image_format)
    return buffer.getvalue()


def uploaded(image_format: str = "PNG") -> UploadedAvatar:
    """Builds an uploaded icon in a given format.

    Args:
        image_format (str): The format of the image. Defaults to `"PNG"`.

    Returns:
        UploadedAvatar: The image to validate or store.
    """
    return UploadedAvatar("icon.png", "image/png", image_bytes(image_format))


def test_ten_preset_icons_are_shipped() -> None:
    """The panel offers exactly ten existing SVG icons."""
    directory = images_directory() / "site-icons" / "presets"

    assert len(SITE_ICON_PRESETS) == 10
    for name in SITE_ICON_PRESETS:
        assert (directory / f"{name}.svg").is_file()


def test_references_are_limited_to_the_icons_directory() -> None:
    """Only a preset or the personal icon can be referenced."""
    assert is_valid_reference(preset_reference("dice"))
    assert is_valid_reference(UPLOADED_SITE_ICON_NAME)
    assert not is_valid_reference("")
    assert not is_valid_reference("../outside.png")
    assert not is_valid_reference("presets/unknown.svg")
    assert not is_valid_reference("presets/dice.png")


@pytest.mark.parametrize("image_format", SITE_ICON_FORMATS)
def test_every_announced_format_is_accepted(image_format: str) -> None:
    """ICO, BMP, JPEG and PNG images may be uploaded."""
    validate_site_icon(uploaded(image_format), DEFAULT_MAX_AVATAR_FILE_SIZE)


def test_an_unsupported_format_is_refused() -> None:
    """A GIF cannot be used as a site icon."""
    with pytest.raises(AvatarUploadError) as raised:
        validate_site_icon(uploaded("GIF"), DEFAULT_MAX_AVATAR_FILE_SIZE)

    assert raised.value.reason_key == "settings.site_icon_format"


def test_an_empty_or_too_large_image_is_refused() -> None:
    """The icon obeys the same size limit as an avatar."""
    with pytest.raises(AvatarUploadError) as empty:
        validate_site_icon(UploadedAvatar("empty.png", "image/png", b""), 10)

    assert empty.value.reason_key == "account.upload_empty"
    with pytest.raises(AvatarUploadError) as large:
        validate_site_icon(uploaded(), len(image_bytes()) - 1)

    assert large.value.reason_key == "account.upload_too_large"


@pytest.mark.parametrize("image_format", SITE_ICON_FORMATS)
def test_every_accepted_format_is_converted_to_png(image_format: str) -> None:
    """The crop window always receives a PNG image."""
    result = normalize_site_icon(image_bytes(image_format))

    assert Image.open(io.BytesIO(result)).format == "PNG"


def test_the_store_keeps_a_single_personal_icon(tmp_path: Path) -> None:
    """The staged original and the stored icon follow their full life cycle."""
    store = SiteIconStore(tmp_path)
    icon = uploaded()

    staged = store.stage(icon)
    assert store.read(staged) == icon.data
    assert store.path(UPLOADED_SITE_ICON_NAME) is None

    reference = personal_reference(PROFILE_ID)
    assert store.store(icon, None, DEFAULT_MAX_AVATAR_FILE_SIZE, PROFILE_ID) == (
        reference
    )
    assert store.path(reference) is not None

    store.delete(reference)
    assert store.path(reference) is None
    store.discard(staged)
    assert not staged.exists()
    assert not store.staging_dir.exists()


def test_a_preset_is_never_deleted(tmp_path: Path) -> None:
    """Deleting a preset reference leaves the shipped icons alone."""
    store = SiteIconStore(tmp_path)

    store.delete(preset_reference("crown"))

    assert not (tmp_path / "site-icons").exists()


def test_icon_urls_are_versioned(tmp_path: Path) -> None:
    """Replacing an icon gives it a fresh URL."""
    assets = AssetLibrary(tmp_path)
    directory = tmp_path / "site-icons" / "presets"
    directory.mkdir(parents=True)
    (directory / "heart.svg").write_text("<svg/>", encoding="utf-8")

    assert assets.site_icon_file(preset_reference("heart")) is not None
    url = assets.site_icon_url(preset_reference("heart"))
    assert url is not None
    assert url.startswith(f"{IMAGES_URL_PREFIX}/site-icons/presets/heart.svg?v=")
    assert assets.site_icon_url("") is None
    assert assets.site_icon_url(preset_reference("missing")) is None


def test_the_icon_reference_is_stored_in_the_preferences(
    config: FrontendConfig, server_config_path: Path
) -> None:
    """Changing the icon writes it to the file of the profile at once."""
    assert config.site_icon == ""

    config.site_icon = preset_reference("star")

    content = json.loads(server_config_path.read_text(encoding="utf-8"))
    assert content["site_icon"] == preset_reference("star")
    with pytest.raises(ValueError):
        config.site_icon = "../outside.png"


def test_the_state_selects_a_preset(ui_state: ApplicationState) -> None:
    """A preset icon is resolved to a file and a URL."""
    ui_state.set_site_icon(preset_reference("crown"))

    assert ui_state.config.site_icon == preset_reference("crown")
    assert ui_state.site_icon_file is not None
    assert ui_state.site_icon_url is not None


def test_the_state_replaces_a_personal_icon(
    ui_state: ApplicationState, tmp_path: Path
) -> None:
    """Selecting another icon removes the previous personal image."""
    ui_state.assets = AssetLibrary(tmp_path)
    ui_state.site_icon_store = SiteIconStore(tmp_path)
    ui_state.set_site_icon("", uploaded())
    personal = personal_reference(ui_state.config.active_profile_id)

    assert ui_state.config.site_icon == personal
    assert ui_state.site_icon_store.path(personal) is not None

    ui_state.set_site_icon(preset_reference("globe"))

    assert ui_state.config.site_icon == preset_reference("globe")
    assert ui_state.site_icon_store.path(personal) is None


def test_a_personal_icon_used_by_another_profile_is_kept(
    ui_state: ApplicationState, tmp_path: Path
) -> None:
    """The icon of former versions, shared by two profiles, is not deleted."""
    ui_state.assets = AssetLibrary(tmp_path)
    ui_state.site_icon_store = SiteIconStore(tmp_path)
    config = ui_state.config
    other = config.create_profile("second.example", 2000).id
    (tmp_path / "site-icons").mkdir()
    (tmp_path / "site-icons" / UPLOADED_SITE_ICON_NAME).write_bytes(image_bytes())
    config.site_icon = UPLOADED_SITE_ICON_NAME
    first = config.active_profile_id
    config.activate_profile(other)
    config.site_icon = UPLOADED_SITE_ICON_NAME
    config.activate_profile(first)

    ui_state.set_site_icon(preset_reference("globe"))

    assert ui_state.site_icon_store.path(UPLOADED_SITE_ICON_NAME) is not None
    assert config.profile_settings(other)["site_icon"] == UPLOADED_SITE_ICON_NAME


async def test_the_maximum_size_limits_the_icon_upload(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """The uploader and the validator use the configured avatar limit."""
    ui_state.assets = AssetLibrary(tmp_path)
    ui_state.site_icon_store = SiteIconStore(tmp_path)
    ui_state.config.max_avatar_file_size = 100
    await ui_user.open("/")
    with ui_user:
        picker = SiteIconPicker(ui_state, "")
        await picker._on_upload(
            SimpleNamespace(
                file=SmallFileUpload(
                    name="big.png", content_type="image/png", _data=image_bytes()
                )
            )
        )
        assert picker.upload is None
        assert not ui_state.site_icon_store.directory.exists()


async def test_the_crop_uses_the_icon_store(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """The square crop produces a 64 pixel PNG and frees the original."""
    ui_state.assets = AssetLibrary(tmp_path)
    ui_state.site_icon_store = SiteIconStore(tmp_path)
    original = uploaded()
    staged = ui_state.site_icon_store.stage(original)
    accepted: list[UploadedAvatar] = []

    await ui_user.open("/")
    with ui_user:
        CropDialog(
            ui_state,
            original,
            staged,
            accepted.append,
            lambda: None,
            store=ui_state.site_icon_store,
            output_format="PNG",
            output_size=SITE_ICON_OUTPUT_SIZE,
        )
    await press(ui_user, ui_state.translate("crop.validate"))

    assert len(accepted) == 1
    assert accepted[0].content_type == "image/png"
    assert Image.open(io.BytesIO(accepted[0].data)).size == (
        SITE_ICON_OUTPUT_SIZE,
        SITE_ICON_OUTPUT_SIZE,
    )
    assert not staged.exists()
