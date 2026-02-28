"""
bot.py — Bot de Telegram para Universitario de Deportes
Comandos: /start, /help, /ultimo, /proximo, /tabla, /efemerides, /actualizar
"""

import os
import telebot
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
import json
import threading
import schedule
import time
import subprocess
import sys
from datetime import datetime

load_dotenv()
TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
bot = telebot.TeleBot(TOKEN)

HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EFEMERIDES_PATH = os.path.join(BASE_DIR, 'efemerides.json')

# ---------------------------------------------------------------------------
# Efemérides helpers
# ---------------------------------------------------------------------------

def cargar_efemerides() -> dict:
    try:
        with open(EFEMERIDES_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

EFEMERIDES = cargar_efemerides()

# ---------------------------------------------------------------------------
# Scraping helpers — futbolperuano.com
# ---------------------------------------------------------------------------

def _extraer_partido(match_div) -> dict | None:
    """Extrae campos de un <div class='match'> de futbolperuano.com."""
    try:
        def _team_name(container_div):
            sp = container_div.find('span', class_=lambda c: c and 'team-name' in c and 'd-md-none' in c)
            return sp.get_text(strip=True) if sp else ''

        local_div = match_div.find('div', class_='local-team')
        visit_div = match_div.find('div', class_='visit-team')
        local = _team_name(local_div) if local_div else ''
        visit = _team_name(visit_div) if visit_div else ''

        gl_tag = match_div.find('span', class_='local-result')
        gv_tag = match_div.find('span', class_='visit-result')
        gl = gl_tag.get_text(strip=True) if gl_tag else '?'
        gv = gv_tag.get_text(strip=True) if gv_tag else '?'

        hour_div = match_div.find('div', class_='match-hour')
        hora = hour_div.get_text(strip=True) if hour_div else ''

        # El link contiene la fecha en la URL slug, ej:
        # /liga-1/universitario-de-deportes-vs-adt-tarma-1-febrero-2026-...
        link_href = ''
        if hour_div:
            a = hour_div.find('a')
            if a:
                link_href = a.get('href', '')

        # Extraer fecha legible de la URL slug
        fecha = ''
        import re
        m = re.search(r'(\d{1,2})-([a-z]+)-(\d{4})', link_href)
        if m:
            MESES = {
                'enero':'Enero','febrero':'Febrero','marzo':'Marzo','abril':'Abril',
                'mayo':'Mayo','junio':'Junio','julio':'Julio','agosto':'Agosto',
                'septiembre':'Septiembre','octubre':'Octubre','noviembre':'Noviembre','diciembre':'Diciembre'
            }
            d, mo, y = m.group(1), MESES.get(m.group(2), m.group(2)), m.group(3)
            fecha = f"{d} de {mo} de {y}"

        return {
            'local': local, 'visit': visit,
            'gl': gl, 'gv': gv,
            'hora': hora, 'fecha': fecha,
        }
    except Exception:
        return None


def _get_partidos_universitario() -> list[dict]:
    """Scrapea todos los partidos de Universitario (jugados y por jugar)."""
    url = 'https://www.futbolperuano.com/liga-1/resultados'
    r = requests.get(url, headers=HEADERS, timeout=15)
    soup = BeautifulSoup(r.text, 'html.parser')

    partidos = []
    for match_div in soup.find_all('div', class_='match'):
        if 'Universitario' not in match_div.get_text():
            continue
        data = _extraer_partido(match_div)
        if not data:
            continue

        # Estado del partido (Jugado / Por jugar)
        padre = match_div.parent
        estado_tags = padre.find_all(string=lambda t: t and ('Jugado' in t or 'Por jugar' in t))
        data['estado'] = estado_tags[0].strip() if estado_tags else ''
        partidos.append(data)

    return partidos


def get_ultimo_partido() -> dict | None:
    """Retorna el último partido jugado."""
    try:
        partidos = _get_partidos_universitario()
        jugados = [p for p in partidos if p.get('estado') == 'Jugado']
        return jugados[0] if jugados else None
    except Exception:
        return None


def get_proximo_partido() -> dict | None:
    """Retorna el próximo partido por jugar."""
    try:
        partidos = _get_partidos_universitario()
        proximos = [p for p in partidos if p.get('estado') == 'Por jugar']
        return proximos[0] if proximos else None
    except Exception:
        return None

# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

def actualizar_efemerides():
    global EFEMERIDES
    print(f"[{datetime.now():%Y-%m-%d %H:%M}] ⏰ Actualizando efemérides...")
    try:
        script_path = os.path.join(BASE_DIR, 'build_efemerides.py')
        result = subprocess.run(
            [sys.executable, script_path],
            capture_output=True, text=True, timeout=600
        )
        if result.returncode == 0:
            EFEMERIDES = cargar_efemerides()
            print(f"[{datetime.now():%Y-%m-%d %H:%M}] ✅ Efemérides actualizadas")
        else:
            print(f"[{datetime.now():%Y-%m-%d %H:%M}] ⚠️  Error en scraper:\n{result.stderr}")
    except Exception as e:
        print(f"[{datetime.now():%Y-%m-%d %H:%M}] ❌ Error scheduler: {e}")


def run_scheduler():
    schedule.every().day.at("00:05").do(actualizar_efemerides)
    efem = cargar_efemerides()
    if not efem:
        print("📂 efemerides.json vacío — generando datos iniciales...")
        actualizar_efemerides()
    while True:
        schedule.run_pending()
        time.sleep(60)

# ---------------------------------------------------------------------------
# Comandos del bot
# ---------------------------------------------------------------------------

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    texto = (
        "¡Y dale U\\! 🔴🟡\n\n"
        "Soy tu bot personal de *Universitario de Deportes*\\.\n\n"
        "Comandos disponibles:\n"
        "⚽ /ultimo — Resultado del último partido\n"
        "📅 /proximo — Próximo partido de la U\n"
        "📊 /tabla — Posición en la tabla de Liga 1\n"
        "📜 /efemerides — Un día como hoy en la historia crema\n"
        "🔄 /actualizar — Forzar actualización de efemérides"
    )
    bot.reply_to(message, texto, parse_mode="MarkdownV2")


@bot.message_handler(commands=['ultimo'])
def ultimo_partido(message):
    bot.send_chat_action(message.chat.id, 'typing')
    partido = get_ultimo_partido()

    if partido:
        local, visit = partido['local'], partido['visit']
        gl, gv = partido['gl'], partido['gv']
        fecha = partido.get('fecha', '')
        hora  = partido.get('hora', '')

        if 'Universitario' in local:
            resultado_emoji = '🟢' if int(gl) > int(gv) else ('🔴' if int(gl) < int(gv) else '🟡')
        else:
            resultado_emoji = '🟢' if int(gv) > int(gl) else ('🔴' if int(gv) < int(gl) else '🟡')

        respuesta = (
            f"🔙 *Último Resultado*\n\n"
            f"{resultado_emoji} *{local} {gl} \\- {gv} {visit}*\n"
            f"📅 {fecha}   🕐 {hora}\n"
            f"🏆 Liga 1 2026 \\| Torneo Apertura"
        )
        bot.reply_to(message, _escape_md(respuesta), parse_mode="MarkdownV2")
    else:
        bot.reply_to(message, "No encontré el último partido\\. Intenta más tarde\\.", parse_mode="MarkdownV2")


@bot.message_handler(commands=['proximo'])
def proximo_partido(message):
    bot.send_chat_action(message.chat.id, 'typing')
    partido = get_proximo_partido()

    if partido:
        local, visit = partido['local'], partido['visit']
        fecha = partido.get('fecha', 'Próximamente')
        hora  = partido.get('hora', '')

        respuesta = (
            f"📅 *Próximo Partido de la U*\n\n"
            f"⚽ *{local} vs {visit}*\n"
            f"🗓️ {fecha}   🕐 {hora}\n"
            f"🏆 Liga 1 2026 \\| Torneo Apertura\n"
            f"🏟️ Estadio Monumental \\- Lima"
        )
        bot.reply_to(message, _escape_md(respuesta), parse_mode="MarkdownV2")
    else:
        bot.reply_to(message, "No hay próximos partidos programados aún\\.", parse_mode="MarkdownV2")


@bot.message_handler(commands=['efemerides'])
def efemerides_dia(message):
    hoy = datetime.now()
    dia = str(hoy.day).zfill(2)
    mes = str(hoy.month).zfill(2)
    llave_hoy = f"{dia}/{mes}"
    datos_efem = cargar_efemerides()
    eventos = datos_efem.get(llave_hoy, [])

    if eventos:
        respuesta = f"📅 *Un día como hoy \\({llave_hoy}\\) en la historia de la U:*\n\n"
        for evento in eventos[:5]:
            respuesta += f"• {_escape_md(evento)}\n\n"
        respuesta += "_Fuente: daleucampeon\\.com_"
        bot.reply_to(message, respuesta, parse_mode="MarkdownV2")
    else:
        bot.reply_to(
            message,
            f"📅 Hoy {llave_hoy} no hay efemérides registradas\\.\n_Usa /actualizar si crees que faltan datos\\._",
            parse_mode="MarkdownV2"
        )


@bot.message_handler(commands=['tabla'])
def tabla_posiciones(message):
    bot.send_chat_action(message.chat.id, 'typing')
    url = "https://www.futbolperuano.com/liga-1/tabla-de-posiciones"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(r.text, 'html.parser')
        tablas = soup.find_all('table')
        if not tablas:
            bot.reply_to(message, "No pude leer la tabla actual, intenta más tarde\\.", parse_mode="MarkdownV2")
            return

        encontrado = False
        for row in tablas[0].find_all('tr'):
            cols = row.find_all(['th', 'td'])
            textos = [c.get_text(strip=True).replace('\n', ' ') for c in cols]
            if len(textos) > 2 and 'Universitario' in textos[1]:
                pos = textos[0]
                pj  = textos[2] if len(textos) > 2 else '?'
                gf  = textos[6] if len(textos) > 6 else '?'
                gc  = textos[7] if len(textos) > 7 else '?'
                pts = textos[9] if len(textos) > 9 else '?'

                respuesta = (
                    f"📊 *Tabla Liga 1 — 2026*\n\n"
                    f"🔴🟡 Universitario está en el puesto *\\#{pos}*\n"
                    f"Puntos: *{pts}*   PJ: {pj}   GF: {gf}   GC: {gc}"
                )
                bot.reply_to(message, respuesta, parse_mode="MarkdownV2")
                encontrado = True
                break

        if not encontrado:
            bot.reply_to(message, "No encontré a la U en la tabla\\. ¡Qué raro\\!", parse_mode="MarkdownV2")
    except Exception as e:
        print(f"Error tabla: {e}")
        bot.reply_to(message, "Error técnico al buscar la tabla\\.", parse_mode="MarkdownV2")


@bot.message_handler(commands=['actualizar'])
def forzar_actualizacion(message):
    bot.reply_to(message, "⏳ Actualizando efemérides\\.\\.\\. \\(puede tardar unos minutos\\)", parse_mode="MarkdownV2")
    def _run():
        actualizar_efemerides()
        efem = cargar_efemerides()
        n_fechas = len(efem)
        n_partidos = sum(len(v) for v in efem.values())
        bot.send_message(
            message.chat.id,
            f"✅ Efemérides listas: *{n_fechas}* fechas • *{n_partidos}* partidos históricos\\.",
            parse_mode="MarkdownV2"
        )
    threading.Thread(target=_run, daemon=True).start()


# ---------------------------------------------------------------------------
# Utilidad: escapar caracteres especiales para MarkdownV2
# ---------------------------------------------------------------------------

def _escape_md(text: str) -> str:
    """Escapa caracteres especiales de MarkdownV2 que no sean ya asteriscos/guiones bajos de formato."""
    # Caracteres a escapar en MarkdownV2 fuera de formato: _ * [ ] ( ) ~ ` > # + - = | { } . !
    SPECIAL = r'\_*[]()~`>#+-=|{}.!'
    result = []
    i = 0
    while i < len(text):
        c = text[i]
        # Si el usuario ya escapó el caracter, no volver a escaparlo
        if c == '\\' and i + 1 < len(text) and text[i+1] in SPECIAL:
            result.append(text[i:i+2])
            i += 2
            continue
            
        if c in SPECIAL:
            # Solo escapamos si no es parte de un bloque de formato básico (muy simplificado)
            # Para una implementación perfecta se necesitaría un parser de markdown real.
            # Por ahora, escapamos todo lo que no esté explícitamente como formato en el código.
            result.append('\\' + c)
        else:
            result.append(c)
        i += 1
    return ''.join(result)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    print("🔴🟡 Iniciando el bot crema...")

    scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
    scheduler_thread.start()
    print("⏰ Scheduler iniciado (actualización diaria de efemérides a las 00:05)")

    print("🤖 Bot en polling... (Ctrl+C para detener)")
    bot.polling(none_stop=True, interval=1, timeout=30)
