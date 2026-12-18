"""Contact sheets: nine frames for the price of one picture."""
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

TILE = 448
FONT = ImageFont.load_default(size=34)


def contact_sheet(frames: list[bytes]) -> bytes:
    """Up to nine frames in a 3x3 grid, numbered 1 to 9. Code, not the model, knows each tile's time."""
    tiles = []
    for data in frames[:9]:
        with Image.open(BytesIO(data)) as im:
            im = im.convert("RGB")
            im.thumbnail((TILE, TILE))
            tiles.append(im)
    w, h = max(t.width for t in tiles), max(t.height for t in tiles)
    sheet = Image.new("RGB", (w * 3, h * -(-len(tiles) // 3)), "black")
    draw = ImageDraw.Draw(sheet)
    for n, tile in enumerate(tiles):
        x, y = n % 3 * w, n // 3 * h
        sheet.paste(tile, (x, y))
        draw.rectangle((x, y, x + 34, y + 40), fill="black")
        draw.text((x + 8, y), str(n + 1), fill="white", font=FONT)
    out = BytesIO()
    sheet.save(out, "JPEG", quality=80)
    return out.getvalue()


def picture(data: bytes) -> dict:
    return {"image": {"format": "jpeg", "source": {"bytes": data}}}
