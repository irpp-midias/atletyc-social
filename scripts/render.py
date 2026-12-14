"""Renderiza os slides HTML de um post em JPEG 1080x1350 (feed) ou 1080x1920 (story).

Uso: python scripts/render.py posts/01-manifesto
Cada arquivo slideNN.html vira out/NN.jpg. A pasta out/ é limpa antes de cada lote.
"""
import asyncio
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright


async def render(pasta: Path):
    meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    w, h = (1080, 1920) if meta.get("formato") == "story" else (1080, 1350)
    slides = sorted(pasta.glob("slide*.html"))
    if not slides:
        sys.exit(f"FAIL: nenhum slide em {pasta}")
    out = pasta / "out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for s in slides:
            pg = await b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            await pg.goto(s.resolve().as_uri())
            await pg.evaluate("document.fonts.ready")
            # Quadros (iframe) com outro post dentro, como no story "post novo": espera as fontes deles também
            await pg.evaluate("Promise.all([...document.querySelectorAll('iframe')].map(f => f.contentDocument ? f.contentDocument.fonts.ready : null))")
            if not await pg.evaluate("document.fonts.check(\"800 40px 'Bricolage Grotesque'\")"):
                sys.exit(f"FAIL: fonte não carregou em {s.name}")
            estouro = await pg.evaluate(
                "[...document.querySelectorAll('body *')].some(e => e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflow === 'visible')"
            )
            if estouro:
                print(f"WARN: possível texto estourando a caixa em {s.name}")
            n = re.sub(r"\D", "", s.stem) or "01"
            png = out / f"{n}.png"
            await pg.screenshot(path=str(png), clip={"x": 0, "y": 0, "width": w, "height": h})
            await pg.close()
            jpg = out / f"{n}.jpg"
            Image.open(png).convert("RGB").save(jpg, "JPEG", quality=92)
            png.unlink()
            assert Image.open(jpg).size == (w, h), "dimensão errada"
            print(f"PASS: {jpg} {w}x{h}")
        await b.close()


if __name__ == "__main__":
    asyncio.run(render(Path(sys.argv[1])))
