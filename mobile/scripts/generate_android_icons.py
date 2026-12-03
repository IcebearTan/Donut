"""Generate Android mipmap launcher icons & branded splash drawables for Donut & Will flavors."""

from pathlib import Path
from PIL import Image, ImageDraw

PORTAL_ROOT = Path(__file__).resolve().parents[2]
ANDROID_SRC = PORTAL_ROOT / "mobile" / "android" / "app" / "src"

LEGACY_SIZES = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}

FOREGROUND_SIZES = {
    "mipmap-mdpi": 108,
    "mipmap-hdpi": 162,
    "mipmap-xhdpi": 216,
    "mipmap-xxhdpi": 324,
    "mipmap-xxxhdpi": 432,
}

FLAVORS = {
    "donut": {
        "icon": PORTAL_ROOT / "frontend" / "public" / "icons" / "icon-512.png",
        "adaptive_src": PORTAL_ROOT / "frontend" / "public" / "icons" / "icon-512.png",
        # icon-512 already contains balanced outer margin (donut ~73.8% of canvas);
        # scaling to 74% of 108dp makes the visible 72dp icon match the PWA home-screen icon.
        "adaptive_scale": 0.74,
        "bg_hex": "#F9F7F2",
        "splash_bg_hex": "#F9F7F2",
        "splash_bg_dark": "#212121",
    },
    "will": {
        "icon": PORTAL_ROOT / "frontend" / "public" / "brand" / "icon-512.png",
        "adaptive_src": PORTAL_ROOT / "frontend" / "public" / "brand" / "icon-maskable-512.png",
        # maskable source already has safe margins (wordmark ~65.6% width);
        # 74% of 108dp keeps generous breathing room inside circular & squircle masks.
        "adaptive_scale": 0.74,
        "bg_hex": "#FFFFFF",
        "splash_bg_hex": "#FBFCF9",
        "splash_bg_dark": "#141A16",
    },
}


def make_round(img: Image.Image) -> Image.Image:
    size = img.size[0]
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def make_adaptive_foreground(src: Image.Image, canvas_size: int, scale: float) -> Image.Image:
    inner = int(round(canvas_size * scale))
    resized = src.resize((inner, inner), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    offset = (canvas_size - inner) // 2
    canvas.paste(resized, (offset, offset), resized)
    return canvas


def generate_flavor(name: str, cfg: dict) -> None:
    res_dir = ANDROID_SRC / name / "res"
    icon_src = Image.open(cfg["icon"]).convert("RGBA")
    adaptive_src = (
        Image.open(cfg["adaptive_src"]).convert("RGBA")
        if cfg["adaptive_src"].exists()
        else icon_src
    )
    adaptive_scale = float(cfg.get("adaptive_scale", 0.72))

    for bucket, size in LEGACY_SIZES.items():
        out_dir = res_dir / bucket
        out_dir.mkdir(parents=True, exist_ok=True)
        sq = icon_src.resize((size, size), Image.Resampling.LANCZOS)
        sq.save(out_dir / "ic_launcher.png", optimize=True)
        make_round(sq).save(out_dir / "ic_launcher_round.png", optimize=True)

    for bucket, size in FOREGROUND_SIZES.items():
        out_dir = res_dir / bucket
        out_dir.mkdir(parents=True, exist_ok=True)
        fg = make_adaptive_foreground(adaptive_src, size, adaptive_scale)
        fg.save(out_dir / "ic_launcher_foreground.png", optimize=True)

    # Solid brand background color & clean centered splash drawable (light + dark)
    values_dir = res_dir / "values"
    values_dir.mkdir(parents=True, exist_ok=True)
    (values_dir / "ic_launcher_background.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n'
        f"<resources>\n"
        f'    <color name="ic_launcher_background">{cfg["bg_hex"]}</color>\n'
        f'    <color name="splash_background">{cfg["splash_bg_hex"]}</color>\n'
        f"</resources>\n",
        encoding="utf-8",
    )

    values_night = res_dir / "values-night"
    values_night.mkdir(parents=True, exist_ok=True)
    (values_night / "colors.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n'
        f"<resources>\n"
        f'    <color name="splash_background">{cfg["splash_bg_dark"]}</color>\n'
        f"</resources>\n",
        encoding="utf-8",
    )

    drawable_dir = res_dir / "drawable"
    drawable_dir.mkdir(parents=True, exist_ok=True)
    splash_logo = icon_src.resize((288, 288), Image.Resampling.LANCZOS)
    splash_logo.save(drawable_dir / "splash_logo.png", optimize=True)
    (drawable_dir / "splash.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<layer-list xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <item android:drawable="@color/splash_background" />\n'
        '    <item android:width="112dp" android:height="112dp" android:gravity="center">\n'
        '        <bitmap android:gravity="fill" android:src="@drawable/splash_logo" />\n'
        "    </item>\n"
        "</layer-list>\n",
        encoding="utf-8",
    )
    print(f"[icons] generated Android mipmaps & splash for {name}")


if __name__ == "__main__":
    for flavor_name, flavor_cfg in FLAVORS.items():
        generate_flavor(flavor_name, flavor_cfg)
