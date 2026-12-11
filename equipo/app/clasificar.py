"""Puntaje + señales -> prioridad. Orden: spam primero, luego de critical hacia low."""

from __future__ import annotations

UMBRAL_SPAM = 2        # suma de pesos de SPAM
UMBRAL_CRITICAL = 12   # solo alcanzable con riesgo_vida
UMBRAL_HIGH = 5
UMBRAL_MEDIUM = 2

# Sin riesgo de vida, el puntaje se topa justo debajo de critical: corte + cobro + "URGENTE!!!"
# suma mucho, pero no es una emergencia de salud.
TOPE_SIN_RIESGO_VIDA = UMBRAL_CRITICAL - 1
# Una pregunta informativa ("¿a qué hora reponen?") no pasa de medium.
TOPE_CONSULTA = UMBRAL_HIGH - 1


def _puntaje_spam(senales: list[str]) -> int:
    for s in senales:
        if s.startswith("spam:"):
            return int(s.split(":", 1)[1])
    return 0


def prioridad(puntaje: int, senales: list[str]) -> str:
    vida = "riesgo_vida" in senales

    if not vida and _puntaje_spam(senales) >= UMBRAL_SPAM:
        return "spam"

    if not vida:
        puntaje = min(puntaje, TOPE_SIN_RIESGO_VIDA)
        if "consulta" in senales:
            puntaje = min(puntaje, TOPE_CONSULTA)

    if puntaje >= UMBRAL_CRITICAL:
        return "critical"
    if puntaje >= UMBRAL_HIGH:
        return "high"
    if puntaje >= UMBRAL_MEDIUM:
        return "medium"
    return "low"
