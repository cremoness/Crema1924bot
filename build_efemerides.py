"""
build_efemerides.py
Scraper de daleucampeon.com para construir el JSON de efemérides.
Extrae partidos históricos desde CampanaYYYY.htm

Genera: efemerides.json  →  { "DD/MM": ["[YYYY] texto del partido", ...] }
Uso: py build_efemerides.py
"""

import requests
from bs4 import BeautifulSoup
import re
import json
import time

URL_BASE = "https://www.daleucampeon.com/"

# Rango de años a scrapear
ANIOS = list(range(1990, 2026))


def limpiar(texto: str) -> str:
    """Limpia whitespace sobrante y caracteres de control."""
    return re.sub(r'\s+', ' ', texto.replace('\r', '').replace('\n', ' ')).strip()


def scrape_campana(anio: int) -> dict:
    """
    Scrapea CampanaYYYY.htm.
    Retorna dict: { "DD/MM": ["[YYYY] Ciudad, DD-MM-YYYY · EQUIPO X-X EQUIPO", ...] }
    """
    url = f"{URL_BASE}Campana{anio}.htm"
    efemerides: dict = {}

    try:
        r = requests.get(url, timeout=15)
        if r.status_code != 200:
            return {}

        r.encoding = "iso-8859-1"
        soup = BeautifulSoup(r.text, "html.parser")
        textos = list(soup.stripped_strings)

        # La fecha viene PARTIDA en dos strings sucesivos:
        # textos[i]   = "Lima, \r\n03-11"   →  contiene DD-MM
        # textos[i+1] = "-2024"             →  contiene -YYYY
        # Unimos los dos para reconstruir la fecha completa.

        i = 0
        while i < len(textos) - 1:
            parte1 = limpiar(textos[i])
            parte2 = limpiar(textos[i + 1])
            unida = parte1 + parte2  # ej: "Lima, 03-11-2024"

            # ¿Hay una fecha completa DD-MM-YYYY en la unión?
            m = re.search(r'(\d{2})-(\d{2})-(\d{4})', unida)
            if m:
                dia, mes, year = m.group(1), m.group(2), m.group(3)
                clave = f"{dia}/{mes}"

                # Las siguientes líneas contienen el marcador:
                # textos[i+2]: "EQUIPO X-X" o "EQUIPO"
                # textos[i+3]: "EQUIPO"  (si el marcador está dividido)
                # Buscamos los próximos 3 strings para armar el marcador
                marcador = ""
                for offset in range(2, 5):
                    if i + offset >= len(textos):
                        break
                    candidato = limpiar(textos[i + offset])
                    # Si tiene un resultado (X-X) y algún equipo
                    if re.search(r'\d\s*[-–]\s*\d', candidato) or 'UNIVERSITARIO' in candidato.upper():
                        sub_sig = limpiar(textos[i + offset + 1]) if i + offset + 1 < len(textos) else ''
                        # ¿El marcador y el equipo están juntos?
                        if re.search(r'\d\s*[-–]\s*\d', candidato) and 'UNIVERSITARIO' in candidato.upper():
                            marcador = candidato
                        else:
                            # Puede estar dividido: "EQUIPO X-X" + "EQUIPO" o al revés
                            combinado = candidato + ' ' + sub_sig
                            if 'UNIVERSITARIO' in combinado.upper() and re.search(r'\d\s*[-–]\s*\d', combinado):
                                marcador = limpiar(combinado)
                            else:
                                marcador = candidato
                        break

                if marcador:
                    entrada = f"[{year}] {parte1} · {marcador}"
                else:
                    entrada = f"[{year}] {parte1}"

                entrada = limpiar(entrada)

                if len(entrada) > 15:
                    if clave not in efemerides:
                        efemerides[clave] = []
                    if entrada not in efemerides[clave]:
                        efemerides[clave].append(entrada)

                i += 2  # saltamos las dos partes de la fecha
                continue

            i += 1

    except requests.exceptions.RequestException as e:
        print(f"  ⚠️  Error de red en {url}: {e}")
    except Exception as e:
        print(f"  ⚠️  Error en {url}: {e}")

    return efemerides


def merge(base: dict, nuevo: dict) -> dict:
    """Combina dos dicts de efemérides sin duplicados."""
    for clave, eventos in nuevo.items():
        if clave not in base:
            base[clave] = []
        for ev in eventos:
            if ev not in base[clave]:
                base[clave].append(ev)
    return base


def main():
    print("=" * 60)
    print("  Scraper de Efemérides - Universitario de Deportes")
    print("=" * 60)

    total: dict = {}
    n_partidos_total = 0

    for anio in ANIOS:
        print(f"📅 {anio}...", end=" ", flush=True)
        datos = scrape_campana(anio)
        if datos:
            n = sum(len(v) for v in datos.values())
            n_partidos_total += n
            total = merge(total, datos)
            print(f"✅ {n} partido(s)")
        else:
            print("— (sin datos)")
        time.sleep(0.4)  # pausa cortés al servidor

    print(f"\n{'=' * 60}")
    print(f"  Total: {len(total)} fechas únicas · {n_partidos_total} partidos")
    print("=" * 60)

    with open("efemerides.json", "w", encoding="utf-8") as f:
        json.dump(total, f, indent=4, ensure_ascii=False)
    print("✅ efemerides.json generado exitosamente.")


if __name__ == "__main__":
    main()
