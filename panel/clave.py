"""Genera PANEL_CLAVE_HASH sin mostrar ni guardar la contraseña:  python -m panel.clave"""

from getpass import getpass

from .acceso import crear_hash


def main() -> None:
    clave = getpass("Contraseña nueva del panel (no se ve al escribir): ")
    if len(clave) < 10:
        raise SystemExit("Muy corta: usá al menos 10 caracteres.")
    if getpass("Repetila: ") != clave:
        raise SystemExit("No coinciden. Probá de nuevo.")
    print("\nCopiá esta línea en tu configuración (es el hash, no la contraseña):\n")
    print("PANEL_CLAVE_HASH=" + crear_hash(clave))


if __name__ == "__main__":
    main()
