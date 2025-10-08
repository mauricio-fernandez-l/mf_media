from pathlib import Path
from typing import Iterable

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS_DIR = PROJECT_ROOT / "mf_media" / "assets"
PNG_NAME = "icon.png"
ICO_NAME = "icon.ico"
ICON_SIZES: Iterable[int] = (512, 256, 192, 128, 96, 64, 48, 32, 24, 16)


def _create_square_image(image: Image.Image, size: int) -> Image.Image:
    ratio = min(size / image.width, size / image.height)
    new_size = (max(1, int(image.width * ratio)), max(1, int(image.height * ratio)))
    resized = image.resize(new_size, Image.LANCZOS)
    square = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    offset = ((size - new_size[0]) // 2, (size - new_size[1]) // 2)
    square.paste(resized, offset, resized)
    return square


def regenerate_icon() -> Path:
    if not ASSETS_DIR.exists():
        raise FileNotFoundError(f"Missing assets directory: {ASSETS_DIR}")

    png_path = ASSETS_DIR / PNG_NAME
    if not png_path.exists():
        raise FileNotFoundError(f"Missing source PNG: {png_path}")

    ico_path = ASSETS_DIR / ICO_NAME

    with Image.open(png_path) as img:
        img = img.convert("RGBA")
        base_dim = max(img.width, img.height, max(ICON_SIZES, default=256))
        base_square = _create_square_image(img, base_dim)
        icon_sizes = [(size, size) for size in ICON_SIZES if size <= base_dim]
        if not icon_sizes:
            fallback = min(img.width, img.height)
            icon_sizes = [(fallback, fallback)]
        base_square.save(ico_path, format="ICO", sizes=icon_sizes)

    return ico_path


def main() -> None:
    ico_path = regenerate_icon()
    print(f"Wrote icon asset to {ico_path}")


if __name__ == "__main__":
    main()
