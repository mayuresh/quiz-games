"""Screenshot comparison for renderer tests, done in the browser (no extra Python packages)."""

import base64

_PIXEL_DIFF_JS = """async ([a, b]) => {
  const load = (s) => new Promise((resolve) => {
    const img = new Image(); img.onload = () => resolve(img); img.src = 'data:image/png;base64,' + s;
  });
  const pixels = (img) => {
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const ctx = c.getContext('2d'); ctx.drawImage(img, 0, 0);
    return ctx.getImageData(0, 0, c.width, c.height).data;
  };
  const [ia, ib] = await Promise.all([load(a), load(b)]);
  if (ia.width !== ib.width || ia.height !== ib.height) return { pixels: -1, maxDelta: 255, meanDelta: 255 };
  const da = pixels(ia), db = pixels(ib);
  let count = 0, maxDelta = 0, total = 0;
  for (let i = 0; i < da.length; i += 4) {
    const d = Math.max(Math.abs(da[i] - db[i]), Math.abs(da[i + 1] - db[i + 1]), Math.abs(da[i + 2] - db[i + 2]));
    total += d;
    if (d) { count++; if (d > maxDelta) maxDelta = d; }
  }
  return { pixels: count, maxDelta, meanDelta: total / (da.length / 4) };
}"""


def image_difference(page, png_a: bytes, png_b: bytes) -> dict:
    """Compare two PNG screenshots using `page`'s browser.

    Returns {'pixels': number of differing pixels, 'maxDelta': largest colour
    difference 0-255, 'meanDelta': average colour difference per pixel}.
    Size mismatch gives maxDelta and meanDelta 255.
    """
    return page.evaluate(
        _PIXEL_DIFF_JS, [base64.b64encode(png_a).decode(), base64.b64encode(png_b).decode()]
    )
