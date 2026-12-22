# -*- coding: utf-8 -*-
"""生成解压工具的图标 icon.ico。"""

from pathlib import Path

from PIL import Image, ImageDraw


def lerp(a: int, b: int, t: float) -> int:
    return int(a + (b - a) * t)


def main() -> None:
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # 蓝色渐变圆角底板
    gradient = Image.new("RGBA", (size, size))
    gd = ImageDraw.Draw(gradient)
    top = (59, 130, 246)
    bottom = (29, 78, 216)
    for y in range(size):
        t = y / (size - 1)
        gd.line(
            [(0, y), (size, y)],
            fill=(lerp(top[0], bottom[0], t), lerp(top[1], bottom[1], t), lerp(top[2], bottom[2], t), 255),
        )
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([36, 36, size - 36, size - 36], radius=190, fill=255)
    img.paste(gradient, (0, 0), mask)

    draw = ImageDraw.Draw(img)

    # 白色文件盒阴影
    draw.rounded_rectangle([232, 336, 812, 806], radius=54, fill=(15, 23, 42, 55))
    # 文件盒主体
    draw.rounded_rectangle([220, 318, 800, 788], radius=54, fill=(255, 255, 255, 255))
    # 盒盖
    draw.rounded_rectangle([184, 262, 836, 402], radius=44, fill=(248, 250, 252, 255))
    draw.rounded_rectangle([184, 262, 836, 402], radius=44, outline=(219, 234, 254, 255), width=8)
    # 盒盖上的小提手
    draw.rounded_rectangle([392, 230, 628, 310], radius=32, fill=(219, 234, 254, 255))

    # 向下的解压箭头
    arrow = (37, 99, 235, 255)
    draw.rounded_rectangle([468, 438, 552, 590], radius=20, fill=arrow)
    draw.polygon([(392, 574), (628, 574), (510, 724)], fill=arrow)

    # 底部托盘线
    draw.rounded_rectangle([300, 718, 720, 748], radius=15, fill=(191, 219, 254, 255))

    out = Path(__file__).resolve().parents[1] / "icon.ico"
    img.save(
        out,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(out)


if __name__ == "__main__":
    main()