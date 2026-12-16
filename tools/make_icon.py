"""生成 Bdcmff 图标。

图形：三只黄色文件夹像扑克牌一样扇形展开，正面那只下方挂蓝色标牌，
标牌里是三个动作标记 —— 解压（↓）、清理（×）、合并（⑂）。透明底，无黑色板。

用法：py tools/make_icon.py
产出：assets/icon.ico（多尺寸）、assets/icon.png（512）、assets/icon-256.png
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# 取自参考图的黄蓝配色
TAB = (223, 164, 20, 255)
TAB_DARK = (196, 140, 12, 255)
BODY = (255, 207, 73, 255)
BODY_LOW = (247, 189, 45, 255)
BLUE = (21, 115, 194, 255)
BLUE_DARK = (17, 74, 139, 255)
WHITE = (244, 249, 255, 255)

S = 1024
FW, FH = 560, 470


def _dim(c, k: float):
    return (int(c[0] * k), int(c[1] * k), int(c[2] * k), 255)


def draw_folder(emblem: bool, dim: bool = False) -> Image.Image:
    """画一只文件夹（可带标牌），返回 RGBA。dim=后层压暗一档做出层次。"""
    img = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    k = 0.92 if dim else 1.0

    # 标签（橙色，高出主体一截）
    d.rounded_rectangle([16, 30, 292, 170], radius=36, fill=_dim(TAB, k))
    d.rounded_rectangle([16, 30, 292, 74], radius=36, fill=_dim(TAB_DARK, k))

    # 主体
    d.rounded_rectangle([16, 112, 544, 452], radius=40, fill=_dim(BODY, k))

    if emblem:
        # 蓝色标牌
        d.rounded_rectangle([104, 300, 456, 404], radius=34, fill=BLUE)
        d.rounded_rectangle([104, 300, 456, 330], radius=24, fill=BLUE_DARK)

        cx = [176, 280, 384]
        top, bot = 330, 382

        # ① 解压：向下箭头 + 底线
        x = cx[0]
        d.line([(x, top + 4), (x, bot - 8)], fill=WHITE, width=13)
        d.polygon([(x - 24, bot - 26), (x + 24, bot - 26), (x, bot - 2)], fill=WHITE)
        d.line([(x - 34, bot + 6), (x + 34, bot + 6)], fill=WHITE, width=10)

        # ② 清理：叉号
        x = cx[1]
        m = 18
        d.line([(x - m, top + 6), (x + m, bot - 4)], fill=WHITE, width=13)
        d.line([(x + m, top + 6), (x - m, bot - 4)], fill=WHITE, width=13)

        # ③ 合并：两路汇成一路
        x = cx[2]
        d.line([(x - 26, top + 2), (x, top + 24)], fill=WHITE, width=12)
        d.line([(x + 26, top + 2), (x, top + 24)], fill=WHITE, width=12)
        d.line([(x, top + 22), (x, bot + 2)], fill=WHITE, width=13)

    return img


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    def place(img: Image.Image, angle: float, dx: int, dy: int) -> None:
        rot = img.rotate(angle, resample=Image.BICUBIC, expand=True)
        canvas.alpha_composite(rot, ((S - rot.width) // 2 + dx, (S - rot.height) // 2 + dy))

    # 扇形：左右两张先放，中间一张压在最上面
    place(draw_folder(False, dim=True), 18, -132, 64)
    place(draw_folder(False, dim=True), -18, 132, 64)
    place(draw_folder(True), 0, 0, 0)

    # 按内容裁切，缩到画布内并居中
    box = canvas.getbbox()
    if box:
        crop = canvas.crop(box)
        inner = 940
        scale = min(inner / crop.width, inner / crop.height)
        crop = crop.resize((max(1, int(crop.width * scale)),
                            max(1, int(crop.height * scale))), Image.LANCZOS)
        out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        out.alpha_composite(crop, ((S - crop.width) // 2, (S - crop.height) // 2))
        canvas = out

    canvas.resize((512, 512), Image.LANCZOS).save(ASSETS / "icon.png")
    canvas.resize((256, 256), Image.LANCZOS).save(ASSETS / "icon-256.png")

    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    canvas.save(ASSETS / "icon.ico", format="ICO", sizes=sizes)
    print("icon ok ->", ASSETS)


if __name__ == "__main__":
    main()
