# Licencias

Registra las licencias de modelos y librerías de IA (plan R7 / §8). Revisar antes
de redistribuir. Los términos de cada modelo se muestran también en el Centro de
modelos de la app.

## Modelos de separación

| Modelo | Uso (preset) | Licencia | Notas |
|---|---|---|---|
| `htdemucs` | Rápido | MIT | `https://github.com/adefossez/demucs/blob/master/LICENSE` |
| `htdemucs_6s` | 6 stems | MIT | ídem Demucs |
| `roformer_bs` (BS-Roformer Viperx-1297) | Equilibrado / Calidad / Voz-Instrumental | MIT | `ultimatevocalremovergui`; descargado por audio-separator, **SHA-256 fijado y verificado** en el catálogo |
| `mdx_extra_q` (UVR-MDX-NET Inst HQ 3) | Calidad máxima | CC-BY-NC-SA 4.0 | **sin uso comercial**; no hornear en imagen distribuidora. SHA-256 fijado y verificado |

## Librerías de IA

| Librería | Licencia | Notas |
|---|---|---|
| PyTorch | BSD-3-Clause | variante CPU por decisión §18 (perfil GPU futuro) |
| demucs | MIT | |
| audio-separator | MIT | |
| essentia | AGPL-3.0 / Apache-2.0 (pkg) | comprobar variante en la imagen |
| librosa | ISC | |
| pyloudnorm | MIT | |
| Discogs-EffNet + modelos Essentia | no comerciales (si se integran) | registro en Fase 5 |

## Herramientas del sistema

| Herramienta | Licencia | Notas |
|---|---|---|
| ffmpeg (Códecs) | LGPL-2.1+ (build Debian) | binario del sistema |
| rubberband-cli | GPL-2.0-or-later | Fase 5: tempo/tono offline del render |

## Política

- Verificar SHA-256 de cada modelo antes de activarlo (Centro de modelos).
- Los modelos **gestionados por audio-separator** también tienen hash fijado en el
  catálogo (se calculó tras su descarga real): si el archivo no coincide, el
  modelo se marca no verificado y el preset queda bloqueado en vez de usarse un
  archivo manipulado. Si upstream cambia el archivo, hay que actualizar el hash
  en `core/app/models/catalog.py` (y documentarlo aquí).
- Ninguna descarga sin acción explícita del usuario (REGLAS §19.3).
- Antes de distribuir la imagen: revisar la columna "sin uso comercial".