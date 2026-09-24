from __future__ import annotations

import sys

USAGE = """models.sh <list|prefetch [preset]|remove <id>|verify>

El Centro de modelos se implementa en la Fase 2 (motores de IA).
Comandos disponibles ahora:
  list    Muestra los motores de separación registrados (solo DSP en Fase 0).
"""

def main() -> int:
    if not sys.argv[1:] or sys.argv[1] in ("-h", "--help"):
        print(USAGE)
        return 0
    cmd = sys.argv[1]
    if cmd == "list":
        print("Motores registrados (Fase 0): dsp_hpss, dsp_midside (modo Sin IA).")
        print("Catálogo de modelos IA disponible en Fase 2.")
        return 0
    print(f"'{cmd}' no implementado hasta Fase 2.")
    return 1

if __name__ == "__main__":
    raise SystemExit(main())