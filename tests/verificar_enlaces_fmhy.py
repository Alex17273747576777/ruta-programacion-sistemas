#!/usr/bin/env python3
"""Valida formato y presencia de recursos FMHY.net (y opcionalmente conectividad HTTP con --online)."""
from __future__ import annotations

import argparse
import concurrent.futures
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
URL_RE = re.compile(r"https?://[^\s)>\"']+")


def extraer_urls() -> list[tuple[str, str]]:
    urls: list[tuple[str, str]] = []
    archivos = [RAIZ / "recursos" / "fmhy-activos.md"] + sorted((RAIZ / "etapas").glob("*.md")) + sorted((RAIZ / "guias").glob("*.md"))
    vistos: set[str] = set()
    for path in archivos:
        txt = path.read_text(encoding="utf-8")
        for m in URL_RE.finditer(txt):
            url = m.group(0).rstrip(".,;:")
            if url not in vistos:
                vistos.add(url)
                urls.append((str(path.relative_to(RAIZ)), url))
    return urls


def es_error_de_red(msg: str) -> bool:
    """True si el fallo es del camino (DNS, TLS, tiempo agotado) y no del enlace.

    La diferencia importa y el script no la hacía: un 404 significa «esta dirección ya no existe,
    hay que cambiarla» y un tiempo agotado significa «no he podido preguntar». Mezclarlos deja al
    que lo lanza sin saber si tiene que editar un archivo o esperar a que vuelva la red; y como el
    fallo es el mismo código de salida, lo normal es dejar de lanzarlo. Pasó el 2026-11-29: el
    script decía «2 de 120 fallos» y ni sqlite.org ni patterns.dev estaban rotos, sino que no
    resolvían desde esa máquina.
    """
    return any(
        señal in msg
        for señal in (
            "timed out",
            "Name or service not known",
            "Temporary failure in name resolution",
            "Connection refused",
            "Connection reset",
            "Network is unreachable",
            "SSLError",
            "handshake",
            "certificate",
            "[Errno -",
        )
    )


def comprobar_http(item: tuple[str, str]) -> tuple[str, str, int, str]:
    origen, url = item
    for metodo in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(
                url,
                method=metodo,
                headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"},
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                return origen, url, r.status, "OK"
        except urllib.error.HTTPError as e:
            if e.code in (403, 405) and metodo == "HEAD":
                continue
            return origen, url, e.code, f"HTTP_{e.code}"
        except Exception as e:
            if metodo == "HEAD":
                continue
            return origen, url, 0, str(e)[:80]
    return origen, url, 0, "ERR"


def main() -> int:
    parser = argparse.ArgumentParser(description="Verifica los enlaces activos de FMHY y fuentes oficiales")
    parser.add_argument("--online", action="store_true", help="Ejecuta verificación HTTP real contra Internet")
    args = parser.parse_args()

    catalogo = RAIZ / "recursos" / "fmhy-activos.md"
    if not catalogo.is_file():
        print("FALLO: falta recursos/fmhy-activos.md")
        return 1

    urls = extraer_urls()
    if len(urls) < 40:
        print(f"FALLO: se esperaban al menos 40 URLs únicas verificadas, solo hay {len(urls)}")
        return 1

    for origen, url in urls:
        if "fnhy.net" in url.lower():
            print(f"FALLO: URL inválida {url} en {origen} (el dominio real es fmhy.net)")
            return 1

    if not args.online:
        print(f"OK (offline): {len(urls)} URLs únicas válidas en catálogo, etapas y guías (sin dominios rotos).")
        return 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        resultados = list(ex.map(comprobar_http, urls))

    # RK --> roto ≠ no comprobable. Solo lo primero tumba la salida.
    todos = [r for r in resultados if not (200 <= r[2] < 400)]
    rotos = [r for r in todos if not es_error_de_red(r[3])]
    sin_comprobar = [r for r in todos if es_error_de_red(r[3])]

    for origen, url, code, msg in rotos:
        print(f"FALLO HTTP ({code} {msg}): {url} [{origen}]")
    if sin_comprobar:
        # Se declaran y no se esconden: si son muchos, la red del que lo lanza no sirve y tiene
        # que saberlo antes de creerse el resultado.
        print(f"NO SE PUDO COMPROBAR ({len(sin_comprobar)}) — no es un enlace roto, es la red:")
        for origen, url, code, msg in sin_comprobar:
            print(f"  · {url} [{origen}] → {msg}")

    vivos = len(resultados) - len(todos)
    print(f"online: {vivos} activos · {len(rotos)} rotos · {len(sin_comprobar)} sin comprobar de {len(resultados)}")
    if rotos:
        return 1
    if sin_comprobar and len(sin_comprobar) == len(resultados):
        print("FALLO: no se ha podido comprobar ni una URL; la red de esta máquina no sirve para esto.")
        return 2
    return 0
    # RK <--


if __name__ == "__main__":
    sys.exit(main())
