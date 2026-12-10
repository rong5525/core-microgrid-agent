from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
files = sorted((root / "reports/figures").glob("Fig*.png"))
thumbs = []
for path in files:
    im = Image.open(path).convert("RGB")
    im.thumbnail((420, 280))
    canvas = Image.new("RGB", (440, 320), "white")
    canvas.paste(im, ((440-im.width)//2, 25))
    ImageDraw.Draw(canvas).text((10, 5), path.stem, fill="#11231f")
    thumbs.append(canvas)
cols = 3; rows = (len(thumbs)+cols-1)//cols
sheet = Image.new("RGB", (cols*440, rows*320), "#eeeeea")
for i, im in enumerate(thumbs): sheet.paste(im, ((i%cols)*440, (i//cols)*320))
sheet.save(root / "reports/figure_contact_sheet.jpg", quality=90)
