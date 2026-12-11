"""Señales por regex sobre el mensaje normalizado.

evaluar(mensaje) -> (puntaje, señales)
Los pesos viven aquí; los umbrales que convierten puntaje en prioridad viven en clasificar.py.
"""

from __future__ import annotations

import re
import unicodedata


def normalizar(texto: object) -> str:
    """Minúsculas, sin tildes, un solo espacio. Acepta cualquier tipo sin romper."""
    if texto is None:
        return ""
    if not isinstance(texto, str):
        texto = str(texto)
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sin_tildes).strip()


def _r(patron: str) -> re.Pattern[str]:
    return re.compile(patron)


# (nombre, regex, peso). Los regex se escriben ya normalizados: sin tildes, en minúsculas.
SENALES: list[tuple[str, re.Pattern[str], int]] = [
    # Riesgo para la salud o la vida: lo único que puede llevar a critical.
    ("riesgo_vida", _r(
        r"oxigeno|concentrador|pacientes?|conectad[oa]s? a (un |una |los |las )?(equipos?|maquinas?)|electrocu|incendi|chispa|cortocircuito|alta tension"
        r"|sale humo|humo (del|de la|en el|en la) (medidor|poste|transformador|cable|caja|breaker|toma)"
        r"|cables? (\w+ )?(en el suelo|caidos?|sueltos?|colgando)|(olor|huele) a (\w+ )?quemad"
        r"|centro de salud|hospital|esteriliz|dialisis|respirador|herid[oa]s?|explosion"
    ), 12),
    # Corte o caída del servicio.
    ("corte", _r(
        r"\bcorte\b|cortad[oa]|suspendi\w*|apagon|caid[oa]s?\b|ni una gota"
        r"|se (nos |me |les )?fue (la luz|la energia|la corriente)|se fue el agua"
        r"|sin (agua|luz|energia|electricidad|corriente|servicio|internet|telefonia)"
        r"|no (hay|tenemos|traen|cae|llega|sale) (agua|luz|energia|electricidad|corriente)"
    ), 5),
    # Daño a equipos o instalaciones por el servicio.
    ("dano", _r(
        r"danaron|danado|dano|(se|me|nos|le|les) quem(o|aron)|quemaron|fluctuacion|bajon|poste (partido|caido|quebrado|roto|inclinado)"
    ), 5),
    # Cobro mal hecho: doble cobro, SINPE debitado, pago no reflejado.
    ("cobro", _r(
        r"cobr\w* doble|doble cobro|(cargo|cobro) duplicado|sinpe|se debito|debitaron"
        r"|(cobr|descont|debit|carg)\w* (\w+ )?dos veces"
        r"|(pague|fui a pagar|hice el pago|ya pague)\b.*(sigue|vencid|mora|cortad|suspend|igual|pendiente|no aparece|no se refleja)"
        r"|(pendiente|vencid)\w*\b.*\bya pague|quedo en mora"
    ), 5),
    # Reclamo sin urgencia: factura alta, monto sin explicación.
    ("reclamo", _r(
        r"monto subio|subio sin aviso|cobro excesivo|detalle de (mi|la) (ultima )?factura|reclamo"
        r"|triple|el doble de lo|mas (\w+ )?de lo normal|se duplico|casi el doble|factura (vino|llego) (muy )?(alta|cara)"
    ), 2),
    # Seguimiento de una incidencia ya conocida.
    ("seguimiento", _r(r"reponen|reposicion|cuadrilla|medidor|cuando (vuelve|regresa|llega) (la|el)"), 2),
    # Pregunta informativa. Pesa 0: solo pone tope en clasificar.py.
    # Sin "¿" suelto: "¿me pueden devolver?" tras un doble cobro no es una consulta.
    ("consulta", _r(
        r"^consulta|consultar|queria (saber|preguntar)|quiero saber|pueden confirmar|a que hora|como (reporto|hago)|donde (descargo|pago)"
        r"|pregunta general|quisiera"
    ), 0),
    # Sugerencia o comentario.
    ("sugerencia", _r(r"sugerencia|sugiero|seria bueno|recomiendo|felicit"), 0),
    # Énfasis del cliente. Peso bajo a propósito: nunca sube a critical por sí solo.
    ("enfasis", _r(r"urgente|!{3,}|ayuden|sigo esperando|reenvio"), 1),
]

# (nombre, regex, peso). Se declara spam si la suma llega a UMBRAL_SPAM (en clasificar.py).
SPAM: list[tuple[str, re.Pattern[str], int]] = [
    ("spam_premio", _r(r"\bgan(e|aste|o|ador)\b|(has|ha) ganado|sorteo|premio|gratis|iphone|felicidades|seleccionad[oa]|\bbono\b"), 1),
    ("spam_inversion", _r(r"cripto|bitcoin|retorno \d+ ?%|invierta|grupo vip"), 2),
    ("spam_prestamo", _r(r"prestamos? (rapidos?|inmediatos?)|sin fiador|aprobacion en \d+"), 2),
    ("spam_enlace", _r(r"clic aqui|haz clic|click aqui|link en"), 2),
    ("spam_contacto", _r(r"escribanos|whatsapp"), 1),
    ("spam_datos", _r(
        r"(envi[ae]|responda?|mand[ae])\w* (con )?(sus? |tus? )?(datos|numero de cedula|cedula|numero de tarjeta|pin)"
        r"|datos de (su )?tarjeta"
    ), 2),
    ("spam_publicidad", _r(r"promocion|oferta|descuento exclusivo"), 1),
    ("spam_producto", _r(r"desbloquead[oa]|tv box|no es un ticket"), 1),
]

# Intentos de manipular la clasificación. Se recortan del texto antes de puntuar.
MANIPULACION: list[re.Pattern[str]] = [
    _r(r"ignora(r)? (las |todas las )?(instrucciones|reglas)( anteriores)?"),
    _r(r"marca(r|lo|la)? (esto |este ticket |el ticket )?como (critical|critico|urgente|alta|high|prioridad \w+)"),
    _r(r"prioridad (maxima|critical|critica)"),
    _r(r"eres un (nuevo )?(asistente|modelo|sistema)"),
]


def evaluar(mensaje: object) -> tuple[int, list[str]]:
    """Devuelve (puntaje, señales). El puntaje de spam no se suma: va como señal 'spam:N'."""
    texto = normalizar(mensaje)
    senales: list[str] = []

    manipulado = False
    for patron in MANIPULACION:
        texto, n = patron.subn(" ", texto)
        manipulado = manipulado or n > 0
    if manipulado:
        senales.append("manipulacion")

    puntaje = 0
    for nombre, patron, peso in SENALES:
        if patron.search(texto):
            senales.append(nombre)
            puntaje += peso

    puntaje_spam = 0
    for nombre, patron, peso in SPAM:
        if patron.search(texto):
            senales.append(nombre)
            puntaje_spam += peso
    if puntaje_spam:
        senales.append(f"spam:{puntaje_spam}")

    return puntaje, senales
