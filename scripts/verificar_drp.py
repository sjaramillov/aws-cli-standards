#!/usr/bin/env python3
"""Comprueba tiempos y concilia un conjunto cerrado de operaciones sintéticas."""

import argparse
import json
from datetime import datetime
from pathlib import Path

HITOS = (
    "impacto", "deteccion", "decision", "destino_verificado",
    "cambio_ruta", "estable_desde", "verificacion_final",
)


def sin_claves_duplicadas(pares):
    resultado = {}
    for clave, valor in pares:
        if clave in resultado:
            raise ValueError(f"campo repetido: {clave}")
        resultado[clave] = valor
    return resultado


def indexar(filas, origen):
    if not isinstance(filas, list):
        raise ValueError(f"{origen} debe ser una lista")
    indice = {}
    for fila in filas:
        if not isinstance(fila, list) or len(fila) != 2 or not all(
            isinstance(v, str) and v.strip() for v in fila
        ):
            raise ValueError(f"{origen} requiere pares de ID y contenido no vacíos")
        clave, contenido = fila
        if clave in indice:
            if origen == "recuperadas":
                raise ValueError("hay efectos duplicados en destino")
            if contenido != indice[clave]:
                raise ValueError("un ID tiene confirmaciones contradictorias")
        indice[clave] = contenido
    return indice


def verificar(datos):
    campos = {*HITOS, "slo_cumplido_en_b", "pendientes", "confirmadas", "recuperadas"}
    if not isinstance(datos, dict) or set(datos) != campos:
        raise ValueError("faltan campos o hay campos desconocidos")
    tiempos = [datetime.strptime(datos[h], "%Y-%m-%dT%H:%M:%SZ") for h in HITOS]
    if tiempos != sorted(tiempos):
        raise ValueError("los hitos no siguen el orden del ejercicio")
    duracion = int((tiempos[-1] - tiempos[0]).total_seconds())
    ventana = int((tiempos[-1] - tiempos[-2]).total_seconds())
    esperadas = indexar(datos["confirmadas"], "confirmadas")
    observadas = indexar(datos["recuperadas"], "recuperadas")
    if not esperadas:
        raise ValueError("sin confirmaciones de referencia no se puede evaluar la pérdida")
    if not isinstance(datos["pendientes"], list):
        raise ValueError("pendientes debe ser una lista")
    if not isinstance(datos["slo_cumplido_en_b"], bool):
        raise ValueError("el resultado del SLO debe ser booleano")
    faltan = len(esperadas.keys() - observadas.keys())
    extras = len(observadas.keys() - esperadas.keys())
    cambios = sum(esperadas[k] != observadas[k] for k in esperadas.keys() & observadas.keys())
    pendientes = len(datos["pendientes"])
    cumple = (
        duracion <= 900 and ventana >= 120 and datos["slo_cumplido_en_b"]
        and not (faltan or extras or cambios or pendientes)
    )
    detalle = (
        f"recuperación={duracion}s ventana={ventana}s "
        f"SLO_B={datos['slo_cumplido_en_b']} confirmadas_únicas={len(esperadas)} "
        f"faltantes={faltan} alteradas={cambios} extras={extras} pendientes={pendientes}"
    )
    return cumple, detalle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archivo", type=Path)
    args = parser.parse_args()
    try:
        datos = json.loads(args.archivo.read_text(encoding="utf-8"),
                           object_pairs_hook=sin_claves_duplicadas)
        cumple, detalle = verificar(datos)
    except (OSError, ValueError, TypeError) as exc:
        print(f"NO EVALUABLE: {exc}")
        return 2
    print("CUMPLE" if cumple else "NO CUMPLE", detalle)
    return 0 if cumple else 1


if __name__ == "__main__":
    raise SystemExit(main())
