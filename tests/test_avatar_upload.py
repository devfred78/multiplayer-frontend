"""Tests of the avatars uploaded by the users.

The images are written in a temporary directory, so no test changes the
images shipped with the project.
"""

import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    fill,
    notified,
    press,
    unique_name,
)
from nicegui import ElementFilter, ui
from nicegui.elements.upload import Upload
from nicegui.elements.upload_files import SmallFileUpload
from nicegui.events import MouseEventArguments
from nicegui.testing.user import User
from PIL import Image

from multiplayer_frontend.assets import AssetLibrary
from multiplayer_frontend.avatar_upload import (
    UploadedAvatar,
    UserAvatarStore,
    is_uploaded_avatar,
    normalize_image,
    parse_reference,
    validate_avatar,
)
from multiplayer_frontend.config import FrontendConfig
from multiplayer_frontend.constants import (
    DEFAULT_MAX_AVATAR_FILE_SIZE,
    IMAGES_URL_PREFIX,
)
from multiplayer_frontend.exceptions import AvatarUploadError
from multiplayer_frontend.i18n import Translator
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.ui.image_crop import (
    CropArea,
    CropDialog,
    CropFrame,
    crop_image,
    initial_area,
)

IDENTIFIER = "12345678-1234-5678-1234-567812345678"
REFERENCE = f"users/{IDENTIFIER}/avatar.png"
LARGE_LIMIT = 10 * 1024 * 1024


def image_bytes(image_format: str = "PNG", size: tuple[int, int] = (32, 32)) -> bytes:
    """Builds the bytes of a small image.

    Args:
        image_format (str): The format of the image. Defaults to `"PNG"`.
        size (tuple[int, int]): Its dimensions. Defaults to `(32, 32)`.

    Returns:
        bytes: The encoded image.
    """
    buffer = io.BytesIO()
    Image.new("RGB", size, (110, 130, 150)).save(buffer, image_format)
    return buffer.getvalue()


def upload(image_format: str = "PNG", size: tuple[int, int] = (32, 32)) -> UploadedAvatar:
    """Builds an uploaded image.

    Args:
        image_format (str): The format of the image. Defaults to `"PNG"`.
        size (tuple[int, int]): Its dimensions. Defaults to `(32, 32)`.

    Returns:
        UploadedAvatar: The image to validate or store.
    """
    content_type = "image/jpeg" if image_format == "JPEG" else "image/png"
    return UploadedAvatar("picture.png", content_type, image_bytes(image_format, size))


def two_color_image() -> bytes:
    """Builds a square image with a red half and a blue half."""
    source = Image.new("RGB", (64, 64), "red")
    source.paste(Image.new("RGB", (32, 64), "blue"), (32, 0))
    buffer = io.BytesIO()
    source.save(buffer, "PNG")
    return buffer.getvalue()


def test_the_crop_keeps_only_the_selected_square() -> None:
    """The result is a zoom of the area inside the frame, not of the whole image."""
    result = crop_image(two_color_image(), CropArea(32, 0, 32), "PNG", size=16)
    cropped = Image.open(io.BytesIO(result))
    assert cropped.size == (16, 16)
    assert cropped.getpixel((0, 0)) == (0, 0, 255)

    # An area running outside the image is brought back inside it.
    clamped = crop_image(two_color_image(), CropArea(60, 0, 32), "PNG", size=16)
    assert Image.open(io.BytesIO(clamped)).getpixel((8, 8)) == (0, 0, 255)


def test_a_rectangular_image_is_cropped_into_a_square() -> None:
    """The crop step produces the square avatar from a non-square original."""
    source = Image.new("RGB", (64, 32), "green")
    buffer = io.BytesIO()
    source.save(buffer, "PNG")

    result = crop_image(buffer.getvalue(), CropArea(16, 0, 32), "PNG", size=16)

    cropped = Image.open(io.BytesIO(result))
    assert cropped.size == (16, 16)
    assert cropped.getpixel((8, 8)) == (0, 128, 0)


def test_exif_rotation_is_applied_to_the_upload() -> None:
    """The browser and the crop step see the same orientation."""
    source = Image.new("RGB", (64, 32), "red")
    exif = Image.Exif()
    exif[274] = 6
    buffer = io.BytesIO()
    source.save(buffer, "JPEG", exif=exif.tobytes())

    normalized = normalize_image(buffer.getvalue(), "JPEG")

    assert Image.open(io.BytesIO(normalized)).size == (32, 64)


def test_jpeg_and_png_images_are_accepted() -> None:
    """Both formats are accepted, whatever the proportions of the image."""
    assert validate_avatar(upload("PNG"), LARGE_LIMIT) == "avatar.png"
    assert validate_avatar(upload("JPEG"), LARGE_LIMIT) == "avatar.jpg"
    assert validate_avatar(upload("PNG", (64, 32)), LARGE_LIMIT) == "avatar.png"


def test_invalid_images_are_refused() -> None:
    """The format and the size of the image are checked."""
    with pytest.raises(AvatarUploadError) as error:
        validate_avatar(upload("GIF"), LARGE_LIMIT)
    assert error.value.reason_key == "account.upload_format"

    with pytest.raises(AvatarUploadError) as error:
        validate_avatar(upload(), 10)
    assert error.value.reason_key == "account.upload_too_large"

    with pytest.raises(AvatarUploadError) as error:
        validate_avatar(UploadedAvatar("empty.png", "image/png", b""), LARGE_LIMIT)
    assert error.value.reason_key == "account.upload_empty"


def test_the_avatar_is_stored_under_the_uuid_of_the_user(tmp_path: Path) -> None:
    """The image is written in a directory named after the user UUID."""
    store = UserAvatarStore(tmp_path)
    reference = store.store(upload("PNG"), IDENTIFIER, None, LARGE_LIMIT)

    assert reference == REFERENCE
    assert (store.users_dir / IDENTIFIER / "avatar.png").read_bytes() == image_bytes()
    assert store.path(reference) == store.users_dir / IDENTIFIER / "avatar.png"


def test_replacing_an_avatar_removes_the_previous_file(tmp_path: Path) -> None:
    """A new image deletes the former one, even when its format changes."""
    store = UserAvatarStore(tmp_path)
    first = store.store(upload("PNG"), IDENTIFIER, None, LARGE_LIMIT)
    directory = store.users_dir / IDENTIFIER

    second = store.store(upload("JPEG"), IDENTIFIER, first, LARGE_LIMIT)

    assert second == f"users/{IDENTIFIER}/avatar.jpg"
    assert sorted(path.name for path in directory.iterdir()) == ["avatar.jpg"]
    store.delete(second)
    assert not directory.exists()


def test_only_valid_references_are_used(tmp_path: Path) -> None:
    """A malformed or unknown reference does not lead outside the images."""
    store = UserAvatarStore(tmp_path)
    assert is_uploaded_avatar(REFERENCE)
    assert not is_uploaded_avatar("avatar_default.svg")
    assert parse_reference("users/../avatar.png") is None
    assert parse_reference("users/not-a-uuid/avatar.png") is None
    assert store.path("users/not-a-uuid/avatar.png") is None

    store.delete("users/../avatar.png")
    store.delete_user("not-a-uuid")
    assert not store.users_dir.exists()


def test_the_configuration_keeps_the_uuid_and_the_size_limit(
    config_path: Path,
) -> None:
    """The identifier of an account and the limit survive a restart."""
    config = FrontendConfig(config_path)
    assert config.max_avatar_file_size == DEFAULT_MAX_AVATAR_FILE_SIZE

    identifier = config.account_uuid("alice")
    assert config.account_uuid("alice") == identifier
    assert config.account_uuid("bob") != identifier
    config.max_avatar_file_size = 1024

    reopened = FrontendConfig(config_path)
    assert reopened.account_uuid("alice") == identifier
    assert reopened.max_avatar_file_size == 1024
    with pytest.raises(ValueError):
        config.max_avatar_file_size = 0


def test_the_asset_library_resolves_uploaded_avatars(tmp_path: Path) -> None:
    """An uploaded image has a URL usable by the interface."""
    library = AssetLibrary(tmp_path)
    path = library.root / "avatars" / REFERENCE
    path.parent.mkdir(parents=True)
    path.write_bytes(image_bytes())

    details = path.stat()
    version = f"{details.st_mtime_ns}-{details.st_size}"
    expected = f"{IMAGES_URL_PREFIX}/avatars/{REFERENCE}?v={version}"
    assert library.uploaded_avatar_url(REFERENCE) == expected
    assert library.avatar_url(REFERENCE) == expected
    assert library.uploaded_avatar_url("users/unknown/avatar.png") is None

    # Replacing the file changes the URL, so the browser does not keep
    # displaying the previous image from its cache.
    path.write_bytes(image_bytes("PNG", (16, 16)))
    assert library.uploaded_avatar_url(REFERENCE) != expected


def test_switching_back_to_a_catalog_avatar_removes_the_upload(
    tmp_path: Path, config_path: Path, translator: Translator
) -> None:
    """Choosing another avatar frees the image previously uploaded."""
    state = ApplicationState(
        config=FrontendConfig(config_path),
        translator=translator,
        assets=AssetLibrary(tmp_path),
    )
    state.update_profile(avatar_upload=upload("PNG"))
    reference = state.config.account_avatar(None)
    assert reference is not None and is_uploaded_avatar(reference)
    assert state.avatar_store.path(reference) is not None

    # An update that says nothing about avatars keeps the uploaded one.
    state.update_profile(language="fr")
    assert state.config.account_avatar(None) == reference
    assert state.avatar_store.path(reference) is not None

    state.update_profile(avatar="background/001:character/001")

    assert state.config.account_avatar(None) == "background/001:character/001"
    assert state.avatar_store.path(reference) is None


def test_deleting_an_account_removes_its_uploaded_avatar(
    tmp_path: Path,
    config_path: Path,
    translator: Translator,
    running_server: ServerHandle,
    session: FrontendSession,
) -> None:
    """The image of a deleted account does not stay on the disk."""
    state = ApplicationState(
        config=FrontendConfig(config_path),
        translator=translator,
        assets=AssetLibrary(tmp_path),
        session=session,
    )
    state.connect(running_server.host, running_server.port)
    state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    username = unique_name("avatar")
    state.create_account(username, "secret", avatar_upload=upload("PNG"))
    reference = state.config.account_avatar(username)
    assert reference is not None and is_uploaded_avatar(reference)
    assert state.avatar_store.path(reference) is not None

    state.delete_account(username)

    assert state.config.account_avatar(username) is None
    assert state.avatar_store.path(reference) is None
    assert not state.avatar_store.user_directory(
        state.config.account_uuid(username)
    ).exists()


def test_an_inherited_uploaded_avatar_belongs_to_the_new_account(
    tmp_path: Path,
    config_path: Path,
    translator: Translator,
    running_server: ServerHandle,
    session: FrontendSession,
) -> None:
    """A guest's image is not shared with the account they create."""
    state = ApplicationState(
        config=FrontendConfig(config_path),
        translator=translator,
        assets=AssetLibrary(tmp_path),
        session=session,
    )
    state.update_profile(avatar_upload=upload("PNG"))
    guest_reference = state.config.account_avatar(None)
    assert guest_reference is not None

    state.connect(running_server.host, running_server.port)
    state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    username = unique_name("inherited")
    state.create_account(username, "secret", avatar=guest_reference)

    reference = state.config.account_avatar(username)
    assert reference is not None and reference != guest_reference
    assert state.avatar_store.path(reference) is not None
    assert state.avatar_store.path(guest_reference) is not None

    state.delete_account(username)
    assert state.avatar_store.path(guest_reference) is not None


@pytest.mark.parametrize("dismiss", [False, True])
async def test_cancelling_the_crop_deletes_the_original_image(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path, dismiss: bool
) -> None:
    """Cancel and native dismissal (Escape or backdrop) discard the original once."""
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    original = upload("PNG")
    staged = ui_state.avatar_store.stage(original)
    accepted: list[UploadedAvatar | None] = []
    await ui_user.open("/")
    with ui_user:
        CropDialog(
            ui_state,
            original,
            staged,
            lambda cropped: accepted.append(cropped),
            lambda: accepted.append(None),
        )
    await ui_user.should_see(ui_state.translate("crop.title"))
    if dismiss:
        with ui_user:
            dialog = next(d for d in ui_user.find(kind=ui.dialog).elements if d.value)
            assert not dialog.props.get("persistent")
            assert not dialog.props.get("no-backdrop-dismiss")
            assert not dialog.props.get("no-esc-dismiss")
            dialog.set_value(False)
    else:
        await press(ui_user, ui_state.translate("crop.cancel"))

    assert accepted == [None]
    assert not staged.exists()
    assert not ui_state.avatar_store.staging_dir.exists()


def mouse_event(kind: str, x: int, y: int, buttons: int = 0) -> MouseEventArguments:
    """Builds a mouse event with image coordinates for the crop frame.

    Args:
        kind (str): The type of the event.
        x (int): The horizontal position, in image pixels.
        y (int): The vertical position, in image pixels.
        buttons (int): The buttons held during the event.

    Returns:
        MouseEventArguments: The simulated event.
    """
    return MouseEventArguments(
        sender=None,
        client=None,
        type=kind,
        image_x=x,
        image_y=y,
        button=0,
        buttons=buttons,
        alt=False,
        ctrl=False,
        meta=False,
        shift=False,
    )


async def test_the_frame_can_be_dragged_and_resized(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """Pointer events move the square frame and resize it from its corner."""
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    original = upload("PNG", (64, 64))
    staged = ui_state.avatar_store.stage(original)
    await ui_user.open("/")
    with ui_user:
        dialog = CropDialog(
            ui_state, original, staged, lambda _: None, lambda: None
        )
        initial = dialog.area

        dialog._on_mouse(mouse_event("pointerdown", 32, 32))
        dialog._on_mouse(mouse_event("pointermove", 60, 32, buttons=1))
        # The frame stops at the right edge of the image.
        assert dialog.area == CropArea(64 - initial.size, initial.y, initial.size)

        dialog._on_mouse(mouse_event("pointerup", 60, 32))
        dialog.area = CropArea(6, 6, 32)
        dialog._on_mouse(mouse_event("pointerdown", 36, 36))
        dialog._on_mouse(mouse_event("pointermove", 40, 40, buttons=1))
        assert dialog.area.size == 36
        dialog._on_mouse(mouse_event("pointerup", 40, 40))

    await press(ui_user, ui_state.translate("crop.cancel"))
    assert not staged.exists()


@pytest.mark.parametrize("size", [(64, 64), (48, 32), (32, 48), (4000, 100)])
def test_the_initial_frame_stays_inside_the_image(size: tuple[int, int]) -> None:
    """The frame shown on opening is a square well inside the original image."""
    area = initial_area(*size)
    assert area.size <= min(size)
    assert area.x >= 0 and area.y >= 0
    assert area.x + area.size <= size[0]
    assert area.y + area.size <= size[1]
    assert area.size < min(size), "The corner handles need room to be clicked."


async def test_every_corner_resizes_the_frame(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """Each corner resizes the square without moving the opposite corner."""
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    original = upload("PNG", (64, 64))
    staged = ui_state.avatar_store.stage(original)
    await ui_user.open("/")
    with ui_user:
        dialog = CropDialog(ui_state, original, staged, lambda _: None, lambda: None)
        start = CropArea(13, 13, 38)
        for corner, (down, move, expected) in {
            "nw": ((13, 13), (9, 9), CropArea(9, 9, 42)),
            "ne": ((51, 13), (55, 9), CropArea(13, 9, 42)),
            "sw": ((13, 51), (9, 55), CropArea(9, 13, 42)),
            "se": ((51, 51), (55, 55), CropArea(13, 13, 42)),
        }.items():
            dialog.area = start
            dialog._on_mouse(mouse_event("pointerdown", *down))
            dialog._on_mouse(mouse_event("pointermove", *move, buttons=1))
            dialog._on_mouse(mouse_event("pointerup", *move))
            assert dialog.area == expected, corner

        # Dragging a corner far beyond the picture keeps the frame inside it.
        dialog.area = start
        dialog._on_mouse(mouse_event("pointerdown", 51, 51))
        dialog._on_mouse(mouse_event("pointermove", 200, 200, buttons=1))
        assert dialog.area == CropArea(13, 13, 51)
    await press(ui_user, ui_state.translate("crop.cancel"))
    assert not staged.exists()


async def test_the_frame_is_rendered_by_a_browser_component(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """The crop frame handles pointers locally, without server round trips."""
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    original = upload("PNG", (64, 48))
    staged = ui_state.avatar_store.stage(original)
    await ui_user.open("/")
    with ui_user:
        dialog = CropDialog(ui_state, original, staged, lambda _: None, lambda: None)
        frames = list(ElementFilter(kind=CropFrame, only_visible=True))
        assert len(frames) == 1
        assert frames[0]._props["natural"] == [64, 48]
        assert frames[0]._props["area"] == [
            dialog.area.x,
            dialog.area.y,
            dialog.area.size,
        ]
    await press(ui_user, ui_state.translate("crop.cancel"))
    assert not staged.exists()


async def test_the_area_reported_by_the_browser_is_cropped(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """The values emitted when the pointer is released drive the crop."""
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    original = UploadedAvatar("half.png", "image/png", two_color_image())
    staged = ui_state.avatar_store.stage(original)
    accepted: list[UploadedAvatar] = []
    await ui_user.open("/")
    with ui_user:
        dialog = CropDialog(
            ui_state, original, staged, lambda cropped: accepted.append(cropped), lambda: None
        )
        dialog._on_crop(SimpleNamespace(args={"x": 32, "y": 0, "size": 32}))
        assert dialog.area == CropArea(32, 0, 32)
    await press(ui_user, ui_state.translate("crop.validate"))
    assert len(accepted) == 1
    assert Image.open(io.BytesIO(accepted[0].data)).getpixel((0, 0)) == (0, 0, 255)


async def test_the_avatar_is_generated_only_when_validated(
    ui_user: User,
    ui_state: ApplicationState,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Moving the frame never crops the image again."""
    from multiplayer_frontend.ui import image_crop as crop_module

    calls: list[CropArea] = []
    real_crop = crop_module.crop_image

    def counting_crop(data: bytes, area: CropArea, image_format: str) -> bytes:
        calls.append(area)
        return real_crop(data, area, image_format)

    monkeypatch.setattr(crop_module, "crop_image", counting_crop)
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    original = upload("PNG", (64, 64))
    staged = ui_state.avatar_store.stage(original)
    await ui_user.open("/")
    with ui_user:
        dialog = CropDialog(
            ui_state, original, staged, lambda _: None, lambda: None
        )
        dialog._on_mouse(mouse_event("pointerdown", 32, 32))
        dialog._on_mouse(mouse_event("pointermove", 40, 32, buttons=1))
        dialog._on_mouse(mouse_event("pointerup", 40, 32))
    assert calls == []

    await press(ui_user, ui_state.translate("crop.validate"))
    assert calls == [dialog.area]


async def test_validating_the_crop_keeps_the_cropped_image(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """Validating returns a square avatar and removes the staged original."""
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    original = UploadedAvatar("half.png", "image/png", two_color_image())
    staged = ui_state.avatar_store.stage(original)
    accepted: list[UploadedAvatar] = []
    await ui_user.open("/")
    with ui_user:
        dialog = CropDialog(
            ui_state,
            original,
            staged,
            lambda cropped: accepted.append(cropped),
            lambda: None,
        )
        dialog.area = CropArea(32, 0, 32)
    await ui_user.should_see(ui_state.translate("crop.title"))
    await press(ui_user, ui_state.translate("crop.validate"))

    assert dialog.area == CropArea(32, 0, 32)
    assert len(accepted) == 1
    assert accepted[0].content_type == "image/png"
    assert Image.open(io.BytesIO(accepted[0].data)).size == (512, 512)
    assert Image.open(io.BytesIO(accepted[0].data)).getpixel((0, 0)) == (0, 0, 255)
    assert not staged.exists()
    assert not ui_state.avatar_store.staging_dir.exists()


async def test_the_profile_window_saves_an_uploaded_image(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    tmp_path: Path,
) -> None:
    """A user may upload an image from the avatar picker of the profile."""
    ui_state.assets = AssetLibrary(tmp_path)
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.edit_profile"))
    ui_user.find("profile-avatar").click()
    with ui_user:
        uploader = [
            element
            for element in ElementFilter(kind=Upload, only_visible=True)
        ][-1]
        await uploader.handle_uploads(
            [
                SmallFileUpload(
                    name="me.png",
                    content_type="image/png",
                    _data=image_bytes("PNG", (48, 32)),
                )
            ]
        )
    await ui_user.should_see(ui_state.translate("crop.title"))
    assert list(ui_state.avatar_store.staging_dir.iterdir())
    await press(ui_user, ui_state.translate("crop.validate"))
    await notified(ui_user, ui_state.translate("account.upload_ready"))
    assert not ui_state.avatar_store.staging_dir.exists()
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("profile.save_changes"))
    await notified(ui_user, ui_state.translate("profile.saved"))

    reference = ui_state.config.account_avatar(ADMIN_USERNAME)
    assert reference is not None and is_uploaded_avatar(reference)
    assert ui_state.avatar_store.path(reference) is not None


async def test_an_invalid_upload_is_refused_by_the_picker(
    ui_user: User, ui_state: ApplicationState, tmp_path: Path
) -> None:
    """An unsupported format is refused and no file is written."""
    from multiplayer_frontend.ui.components import AvatarPicker

    ui_state.avatar_store = UserAvatarStore(tmp_path)
    await ui_user.open("/")
    with ui_user:
        picker = AvatarPicker(ui_state, ui_state.translate("account.choose_avatar"))
        await picker._on_upload(
            SimpleNamespace(
                file=SmallFileUpload(
                    name="animated.gif",
                    content_type="image/gif",
                    _data=image_bytes("GIF", (32, 32)),
                )
            )
        )
        assert picker.upload is None
        assert not ui_state.avatar_store.users_dir.exists()


async def test_the_settings_change_the_maximum_size(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The administrator may change the limit without changing the server."""
    from conftest import fill

    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    from multiplayer_frontend.constants import MainAreaMode

    ui_state.mode = MainAreaMode.SERVER_SETTINGS
    await ui_user.open("/")

    await fill(ui_user, ui_state.translate("settings.avatar_max_size"), 3)
    await press(ui_user, ui_state.translate("settings.save_frontend"))
    await notified(ui_user, ui_state.translate("settings.frontend_saved"))

    assert ui_state.config.max_avatar_file_size == 3 * 1024 * 1024


async def test_the_uploader_shows_the_configured_size(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """The hint of the upload zone uses the limit stored by the frontend."""
    from multiplayer_frontend.ui.components import AvatarPicker

    ui_state.config.max_avatar_file_size = 2 * 1024 * 1024
    await ui_user.open("/")
    with ui_user:
        AvatarPicker(ui_state, ui_state.translate("account.choose_avatar"))
        labels = [element.text for element in ElementFilter(kind=ui.label)]
    assert ui_state.translate("account.upload_hint", size=2) in labels


@pytest.mark.parametrize("kind", ["game", "group"])
async def test_personal_illustration_is_saved_only_on_creation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle,
    tmp_path: Path, kind: str,
) -> None:
    """The creation draft keeps the crop in memory until the server accepts it."""
    ui_state.assets = AssetLibrary(tmp_path)
    ui_state.avatar_store = UserAvatarStore(tmp_path)
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    name = unique_name(kind)
    await press(ui_user, ui_state.translate(f"home.new_{kind}"))
    await fill(ui_user, ui_state.translate(f"new_{kind}.name"), name)
    ui_user.find(f"new-{kind}-image").click()
    with ui_user:
        uploader = list(ElementFilter(kind=Upload, only_visible=True))[-1]
        await uploader.handle_uploads([
            SmallFileUpload(name="board.png", content_type="image/png",
                            _data=image_bytes("PNG", (96, 64)))
        ])
    await press(ui_user, ui_state.translate("crop.validate"))
    await press(ui_user, ui_state.translate("common.confirm"))
    assert not ui_state.avatar_store.staging_dir.exists()
    assert not (tmp_path / "illustrations" / "uploads").exists()
    await press(ui_user, ui_state.translate("common.create"))
    await notified(ui_user, ui_state.translate(f"new_{kind}.created", name=name))
    if kind == "game":
        game = next(g for g in ui_state.games if g.name == name)
        reference = ui_state.config.game_illustration(game.game_id)
    else:
        group = next(g for g in ui_state.groups if g.name == name)
        reference = ui_state.config.group_illustration(group.group_id)
    assert reference and reference.startswith("uploads/")
    assert ui_state.assets.illustration_url(reference) == f"/images/illustrations/{reference}"
    with Image.open(tmp_path / "illustrations" / reference) as result:
        assert result.size == (512, 512)
