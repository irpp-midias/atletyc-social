"""Publica um post no Instagram @atletyq pela API oficial da Meta.

Teste (padrão): sobe a imagem, cria o container e confere que a Meta processou. Nada vai ao ar.
Publicação: só com PUBLICAR=true. Grava posts/<post>/publicacao.json com o id e o link, ou com o erro.

Variáveis: IG_TOKEN, IG_USER_ID (segredos), POST (pasta), PUBLICAR (true/false).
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


def _litterbox(arquivo, f):
    r = requests.post("https://litterbox.catbox.moe/resources/internals/api.php", headers=UA,
                      data={"reqtype": "fileupload", "time": "1h"},
                      files={"fileToUpload": (arquivo.name, f, "image/jpeg")}, timeout=120)
    return r.text.strip()


def _uguu(arquivo, f):
    r = requests.post("https://uguu.se/upload", headers=UA, files={"files[]": (arquivo.name, f, "image/jpeg")}, timeout=120)
    return r.json()["files"][0]["url"]


def _0x0(arquivo, f):
    r = requests.post("https://0x0.st", headers=UA, data={"expires": "1"}, files={"file": (arquivo.name, f, "image/jpeg")}, timeout=120)
    return r.text.strip()


def subir_temporario(arquivo: Path) -> str:
    """Hospedagem temporária gratuita, só para a Meta baixar. Os arquivos expiram em poucas horas."""
    erros = []
    for nome, fn in (("litterbox", _litterbox), ("uguu", _uguu), ("0x0", _0x0)):
        try:
            with open(arquivo, "rb") as f:
                url = fn(arquivo, f)
            if not url.startswith("https://"):
                raise RuntimeError(f"resposta inesperada: {url[:100]}")
            r = requests.get(url, headers=UA, timeout=60)
            tipo = r.headers.get("content-type", "")
            if r.status_code != 200 or "image" not in tipo:
                raise RuntimeError(f"não serve imagem: HTTP {r.status_code}, {tipo}")
            print(f"imagem hospedada em {nome}")
            return url
        except Exception as e:  # noqa: BLE001
            erros.append(f"{nome}: {e}")
            print(f"WARN: {nome} falhou: {e}")
    raise RuntimeError("não consegui hospedar a imagem: " + " | ".join(erros))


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
    if not re.fullmatch(r"\d{2}-[a-z0-9-]+", POST):
        sys.exit("FAIL: nome de pasta inválido")
    pasta = Path("posts") / POST
    meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    legenda = (pasta / "legenda.txt").read_text(encoding="utf-8").strip()
    imagens = sorted((pasta / "out").glob("*.jpg"))
    reg = pasta / "publicacao.json"

    # Gates da legenda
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

    # Trava de duplicata: mesma legenda nas últimas publicações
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

    print(f"Modo: {'PUBLICAR' if PUBLICAR else 'TESTE (nada vai ao ar)'} | post {POST} | {len(imagens)} imagem(ns)")
    try:
        urls = []
        for img in imagens:
            u = subir_temporario(img)
            urls.append(u)
            print(f"imagem hospedada temporariamente: {img.name}")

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
        info = api("GET", midia, fields="permalink,timestamp")
        reg.write_text(json.dumps({
            "modo": "publicado", "conta": conta, "media_id": midia,
            "permalink": info.get("permalink"), "timestamp": info.get("timestamp"),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"PUBLICADO: {info.get('permalink')}")
    except Exception as e:  # noqa: BLE001
        if PUBLICAR:
            reg.write_text(json.dumps({
                "modo": "falhou", "erro": mascarar(e),
                "quando": datetime.now(timezone.utc).isoformat(),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.exit(f"FAIL: {mascarar(e)}")


if __name__ == "__main__":
    main()
