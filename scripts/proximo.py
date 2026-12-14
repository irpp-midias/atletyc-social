"""Escolhe o post da fila que deve sair agora.

Regra: data de hoje (horário da Bahia), hora já passada, aprovado=true e ainda sem publicacao.json "publicado".
Escreve post=<pasta> em $GITHUB_OUTPUT, ou post= vazio se não houver nada para publicar.
"""
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

agora = datetime.now(ZoneInfo("America/Bahia"))
hoje, hora = agora.strftime("%Y-%m-%d"), agora.strftime("%H:%M")
fila = json.loads(Path("fila.json").read_text(encoding="utf-8"))["posts"]

escolhido = ""
for item in fila:
    if item.get("data") != hoje or not item.get("aprovado") or item.get("hora", "00:00") > hora:
        continue
    reg = Path("posts") / item["post"] / "publicacao.json"
    if reg.exists() and json.loads(reg.read_text(encoding="utf-8")).get("modo") == "publicado":
        print(f"{item['post']}: já publicado, nada a fazer")
        continue
    escolhido = item["post"]
    break

print(f"agora {hoje} {hora} (Bahia) -> post: {escolhido or 'nenhum'}")
with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a", encoding="utf-8") as f:
    f.write(f"post={escolhido}\n")
