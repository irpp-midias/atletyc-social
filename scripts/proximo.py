"""Escolhe o post da fila que deve sair agora.

Regra: aprovado=true, horário marcado já passou (horário da Bahia) há no máximo 20 horas
e ainda sem publicacao.json "publicado". A tolerância existe porque o GitHub às vezes
atrasa os agendamentos em muitas horas. Se houver mais de um, sai o mais antigo;
o próximo sai na execução seguinte.
Escreve post=<pasta> em $GITHUB_OUTPUT, ou post= vazio se não houver nada para publicar.
"""
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Bahia")
TOLERANCIA = timedelta(hours=20)

agora = datetime.now(TZ)
if os.environ.get("AGORA"):  # para teste: AGORA="2026-12-16 12:05"
    agora = datetime.strptime(os.environ["AGORA"], "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
fila = json.loads(Path("fila.json").read_text(encoding="utf-8"))["posts"]

escolhido = ""
for item in sorted(fila, key=lambda i: (i.get("data", ""), i.get("hora", "00:00"))):
    if not item.get("aprovado"):
        continue
    marcado = datetime.strptime(f"{item['data']} {item.get('hora', '00:00')}", "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    if not (marcado <= agora <= marcado + TOLERANCIA):
        continue
    reg = Path("posts") / item["post"] / "publicacao.json"
    if reg.exists() and json.loads(reg.read_text(encoding="utf-8")).get("modo") == "publicado":
        print(f"{item['post']}: já publicado, nada a fazer")
        continue
    escolhido = item["post"]
    break

print(f"agora {agora:%Y-%m-%d %H:%M} (Bahia) -> post: {escolhido or 'nenhum'}")
with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a", encoding="utf-8") as f:
    f.write(f"post={escolhido}\n")
