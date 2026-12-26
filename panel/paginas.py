"""Cuenta las páginas de un PDF sin guardarlo.

Los documentos de clientes son privados: se leen en otro proceso, con límite de memoria y de tiempo, y no
quedan en ningún lado. Un archivo raro tumba ese proceso, no el servidor.
"""

from __future__ import annotations

import os
import subprocess
import sys

try:
    from .datos import Conflicto
except ImportError:  # cuando corre solo, como proceso aparte
    Conflicto = Exception

MAX_MB = 25
SEGUNDOS = 15
MEMORIA = 220 * 1024 * 1024


def contar(archivo) -> int:
    """`archivo` es un archivo abierto en el disco (no se copia a la memoria del servidor)."""
    archivo.seek(0)
    if archivo.read(1024).find(b"%PDF-") < 0:
        raise Conflicto("Ese archivo no es un PDF. Si es Word, guardalo como PDF o escribí las páginas a mano.")
    archivo.seek(0)
    try:
        r = subprocess.run([sys.executable, "-I", __file__], stdin=archivo, capture_output=True, text=True,
                           timeout=SEGUNDOS, env={k: v for k, v in os.environ.items() if k == "SYSTEMROOT"})
    except subprocess.TimeoutExpired:
        raise Conflicto("Ese PDF tarda demasiado. Escribí las páginas a mano.") from None
    if r.stdout.strip() == "clave":
        raise Conflicto("Ese PDF tiene contraseña. Escribí las páginas a mano.")
    if r.returncode or not r.stdout.strip().isdigit() or not int(r.stdout):
        raise Conflicto("No pude leer ese PDF. Escribí las páginas a mano.")
    return int(r.stdout)


def _hijo() -> None:
    from pypdf import PdfReader
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORIA, MEMORIA))
    except ImportError:  # Windows no lo tiene; allá solo se prueba
        pass
    lector = PdfReader(sys.stdin.buffer)
    if lector.is_encrypted and not lector.decrypt(""):
        print("clave")
        return
    print(len(lector.pages))


if __name__ == "__main__":
    _hijo()
