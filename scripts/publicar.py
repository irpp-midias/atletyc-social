"""Publica um post no Instagram @atletyq pela API oficial da Meta.

Teste (padrão): sobe a imagem, cria o container e confere que a Meta processou. Nada vai ao ar.
Publicação: só com PUBLICAR=true. Grava posts/<post>/publicacao.json com o id e o link, ou com o erro.

Variáveis: IG_TOKEN, IG_USER_ID (segredos), POST (pasta), PUBLICAR (true/false),
BASE (posts ou stories; padrão posts). Story: meta.json com "formato": "story", 1 imagem, sem legenda.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://graph.facebook.com"
TOKEN = os.environ["IG_TOKEN"].strip()
UID = os.environ["IG_USER_ID"].strip()
POST = os.environ.get("POST", "").strip()
PUBLICAR = os.environ.get("PUBLICAR", "false").lower() == "true"
BASE = os.environ.get("BASE", "posts").strip()


def mascarar(texto):
    return str(texto).replace(TOKEN, "***") if TOKEN else str(texto)


def api(metodo, caminho, **params):
    params["access_token"] = TOKEN
    r = requests.request(metodo, f"{API}/{caminho}", params=params, timeout=60)
    try:
        dados = r.json()
    except ValueError:
        dados = {"erro_bruto": r.text[:300]}
    if r.status_code >= 400 or "error" in dados:
        msg = dados.get("error", {}).get("message", dados) if isinstance(dados, dict) else dados
        raise RuntimeError(mascarar(f"API {caminho}: HTTP {r.status_code} - {msg}"))
    return dados


UA = {"User-Agent": "atletyq-publisher/1.0"}


def subir_temporario(arquivo: Path) -> str:
    """O workflow já pôs a imagem no próprio repositório (pasta midia/<execução>), que é público.
    Aqui só montamos o link e esperamos o GitHub servir a imagem. O workflow apaga a pasta no fim."""
    base = os.environ.get("MIDIA_BASE", "").rstrip("/")
    if not base:
        raise RuntimeError("MIDIA_BASE não definido")
    url = f"{base}/{arquivo.name}"
    ultimo = ""
    for _ in range(12):
        g = requests.get(url, headers=UA, timeout=60)
        if g.status_code == 200 and g.content[:3] == b"\xff\xd8\xff":
            return url
        ultimo = f"HTTP {g.status_code}"
        time.sleep(5)
    raise RuntimeError(f"o link público não respondeu com a imagem: {ultimo}")


def esperar(container):
    for _ in range(40):
        st = api("GET", container, fields="status_code,status").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {container} com status {st}")
        time.sleep(5)
    raise RuntimeError("Meta não terminou de processar a mídia a tempo")


def main():
    if BASE not in ("posts", "stories"):
        sys.exit("FAIL: BASE precisa ser posts ou stories")
    if not re.fullmatch(r"\d{2}-[a-z0-9-]+", POST):
        sys.exit("FAIL: nome de pasta inválido")
    pasta = Path(BASE) / POST
    meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    story = meta.get("formato") == "story"
    legenda = "" if story else (pasta / "legenda.txt").read_text(encoding="utf-8").strip()
    imagens = sorted((pasta / "out").glob("*.jpg"))
    reg = pasta / "publicacao.json"

    # Trava de duplicata pelo registro local (stories somem em 24h e não têm legenda)
    if reg.exists():
        anterior = json.loads(reg.read_text(encoding="utf-8"))
        if anterior.get("modo") == "publicado":
            print(f"Já publicado em {anterior.get('timestamp')}. Nada a fazer.")
            return

    # Gates
    if story:
        if not imagens or len(imagens) > 10:
            sys.exit(f"FAIL: story precisa de 1 a 10 telas, tem {len(imagens)}")
    else:
        if len(legenda) > 2200:
            sys.exit(f"FAIL: legenda com {len(legenda)} caracteres (máximo 2200)")
        if legenda.count("#") > 30:
            sys.exit("FAIL: mais de 30 hashtags")
        if not imagens or len(imagens) > 10:
            sys.exit(f"FAIL: {len(imagens)} imagens (precisa de 1 a 10)")

    # Trava de conta: o post só vai para a conta indicada no meta.json
    conta = api("GET", UID, fields="username")["username"]
    if conta != meta["conta"]:
        sys.exit(f"FAIL: post é de @{meta['conta']}, token aponta para @{conta}")

    # Trava de duplicata do feed: mesma legenda nas últimas publicações
    if not story:
        recentes = api("GET", f"{UID}/media", fields="caption,permalink,timestamp", limit=15).get("data", [])
        inicio = legenda[:80]
        for m in recentes:
            if (m.get("caption") or "").startswith(inicio):
                print(f"Já publicado: {m.get('permalink')}. Nada a fazer.")
                return

    try:
        limite = api("GET", f"{UID}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
    except RuntimeError as e:
        limite = f"não informado ({e})"
    print(f"Conta @{conta} | limite de publicação 24h: {limite}")

    print(f"Modo: {'PUBLICAR' if PUBLICAR else 'TESTE (nada vai ao ar)'} | {'story' if story else 'post'} {POST} | {len(imagens)} imagem(ns)")
    try:
        urls = []
        for img in imagens:
            u = subir_temporario(img)
            urls.append(u)
            print(f"imagem pronta para a Meta: {img.name}")

        if story:
            # Sequência: cada tela vira um story, na ordem. Retomada: pula telas já publicadas.
            feitas = []
            if reg.exists():
                ant = json.loads(reg.read_text(encoding="utf-8"))
                if ant.get("modo") == "parcial":
                    feitas = ant.get("media_ids", [])
            conts = [api("POST", f"{UID}/media", image_url=u, media_type="STORIES")["id"] for u in urls[len(feitas):]]
            for c in conts:
                esperar(c)
            print(f"{len(conts)} tela(s) de story criadas e processadas pela Meta.")
            if not PUBLICAR:
                print("TESTE OK. Nada foi publicado.")
                return
            for c in conts:
                feitas.append(api("POST", f"{UID}/media_publish", creation_id=c)["id"])
                reg.write_text(json.dumps({"modo": "parcial", "formato": "story", "conta": conta,
                    "media_ids": feitas}, ensure_ascii=False, indent=2), encoding="utf-8")
                time.sleep(3)
            try:
                info = api("GET", feitas[0], fields="permalink,timestamp")
            except RuntimeError:
                info = {"timestamp": datetime.now(timezone.utc).isoformat()}
            reg.write_text(json.dumps({"modo": "publicado", "formato": "story", "conta": conta,
                "media_ids": feitas, "permalink": info.get("permalink"), "timestamp": info.get("timestamp")},
                ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"PUBLICADO: {len(feitas)} tela(s) de story. {info.get('permalink') or ''}")
            return
        if len(urls) == 1:
            container = api("POST", f"{UID}/media", image_url=urls[0], caption=legenda)["id"]
        else:
            filhos = [api("POST", f"{UID}/media", image_url=u, is_carousel_item="true")["id"] for u in urls]
            for fi in filhos:
                esperar(fi)
            container = api("POST", f"{UID}/media", media_type="CAROUSEL", children=",".join(filhos), caption=legenda)["id"]
        esperar(container)
        print("Container criado e processado pela Meta.")

        if not PUBLICAR:
            print("TESTE OK. Nada foi publicado.")
            return

        midia = api("POST", f"{UID}/media_publish", creation_id=container)["id"]
        try:
            info = api("GET", midia, fields="permalink,timestamp")
        except RuntimeError:
            info = {"timestamp": datetime.now(timezone.utc).isoformat()}
        reg.write_text(json.dumps({
            "modo": "publicado", "formato": "story" if story else "feed", "conta": conta, "media_id": midia,
            "permalink": info.get("permalink"), "timestamp": info.get("timestamp"),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"PUBLICADO: {info.get('permalink')}")
    except Exception as e:  # noqa: BLE001
        parcial = reg.exists() and json.loads(reg.read_text(encoding="utf-8")).get("modo") == "parcial"
        if PUBLICAR and parcial:
            print("Parte das telas já foi ao ar; registro 'parcial' mantido para retomar sem repetir.")
        elif PUBLICAR:
            reg.write_text(json.dumps({
                "modo": "falhou", "erro": mascarar(e),
                "quando": datetime.now(timezone.utc).isoformat(),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.exit(f"FAIL: {mascarar(e)}")


if __name__ == "__main__":
    main()
