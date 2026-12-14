"""Escolhe o próximo story da fila que pode ir ao ar agora.

Lê stories/fila.json. Um item só sai se:
- tem "aprovado_por" preenchido (Bia ou Luan, a cada story);
- o horário "quando" já chegou e passou há no máximo 6 horas (story atrasado demais não sai sozinho);
- ainda não tem stories/<story>/publicacao.json com modo "publicado".
Escreve story=<pasta> em $GITHUB_OUTPUT (vazio se nada para publicar). Um por execução.
"""
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

JANELA = timedelta(hours=6)
agora = datetime.now(timezone.utc)
fila = json.loads(Path("stories/fila.json").read_text(encoding="utf-8"))
escolhido = ""
for item in sorted(fila, key=lambda i: i["quando"]):
    nome = item.get("story", "")
    if not re.fullmatch(r"\d{2}-[a-z0-9-]+", nome):
        print(f"ignorado (nome inválido): {nome}")
        continue
    if not (item.get("aprovado_por") or "").strip():
        print(f"aguardando ok: {nome}")
        continue
    quando = datetime.fromisoformat(item["quando"])
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone(timedelta(hours=-3)))
    reg = Path("stories") / nome / "publicacao.json"
    if reg.exists() and json.loads(reg.read_text(encoding="utf-8")).get("modo") == "publicado":
        continue
    if quando > agora:
        print(f"agendado para depois: {nome} ({item['quando']})")
        continue
    if agora - quando > JANELA:
        print(f"PASSOU DA JANELA, não sai sozinho: {nome} ({item['quando']}). Use o disparo manual.")
        continue
    escolhido = nome
    break

print(f"próximo: {escolhido or 'nenhum'}")
with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
    f.write(f"story={escolhido}\n")
