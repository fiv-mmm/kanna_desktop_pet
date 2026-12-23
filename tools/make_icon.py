"""
一键替换应用图标：将你本地保存的任意 PNG/JPG/WEBP 图片（如自己收藏的 Q 版头像）
居中裁切并导出为多尺寸 Windows 图标 assets/app_icon.ico。

用法：
    python tools/make_icon.py path/to/your_image.png
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

OUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "app_icon.ico"


def main():
    if len(sys.argv) < 2:
        print("用法：python make_icon.py <图片路径>")
        sys.exit(1)

    src = Path(sys.argv[1])
    if not src.exists():
        print(f"找不到文件：{src}")
        sys.exit(1)

    img = Image.open(src).convert("RGBA")
    w, h = img.size
    side = min(w, h)
    # Center square crop
    left = (w - side) // 2
    top = (h - side) // 2
    square = img.crop((left, top, left + side, top + side)).resize((256, 256), Image.Resampling.LANCZOS)

    # Rounded square mask for clean taskbar look
    mask = Image.new("L", (256, 256), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((4, 4, 252, 252), radius=48, fill=255)
    out = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    out.paste(square, (0, 0), mask=mask)

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    out.save(OUT_PATH, format="ICO", sizes=sizes)
    print(f"已更新图标：{OUT_PATH}")


if __name__ == "__main__":
    main()
