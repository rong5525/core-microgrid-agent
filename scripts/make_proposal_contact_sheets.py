from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "deliverables" / "Genesis_CORE_Final" / "rendered"


def make(folder: str) -> None:
    files = sorted((BASE / folder).glob("page-*.png"))
    pages = []
    for path in files:
        image = Image.open(path).convert("RGB")
        image.thumbnail((510, 660))
        canvas = Image.new("RGB", (540, 710), "white")
        canvas.paste(image, ((540 - image.width) // 2, 36))
        ImageDraw.Draw(canvas).text((16, 12), f"{folder} — {path.stem}", fill="#10231f")
        pages.append(canvas)
    sheet = Image.new("RGB", (len(pages) * 540, 710), "#e7e7e2")
    for i, page in enumerate(pages):
        sheet.paste(page, (i * 540, 0))
    sheet.save(BASE / f"{folder}_contact.png")


for name in ("EN", "ZH", "REF"):
    make(name)
