"""Acceso al panel: contraseña con hash (scrypt), sesiones, protección CSRF y límite de intentos."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import re
import secrets
from datetime import timedelta

from .datos import Almacen, iso

N, R, P = 2 ** 14, 8, 1          # ~16 MB por intento: suficiente y seguro para una VM chica
DURACION = timedelta(days=7)
MAX_INTENTOS, VENTANA = 5, timedelta(minutes=15)
_FORMATO = re.compile(r"scrypt:(\d+):(\d+):(\d+):([A-Za-z0-9_-]{16,}=*):([A-Za-z0-9_-]{43}=?)")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _de_b64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s.rstrip("=") + "=" * (-len(s.rstrip("=")) % 4))


def crear_hash(clave: str) -> str:
    """Sin signos '$', para que se pueda pegar igual en .env, Docker o PowerShell."""
    sal = secrets.token_bytes(16)
    return f"scrypt:{N}:{R}:{P}:{_b64(sal)}:{_b64(_derivar(clave, sal, N, R, P))}"


def _derivar(clave: str, sal: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(clave.encode(), salt=sal, n=n, r=r, p=p, dklen=32, maxmem=128 * n * r * 2 + 1024 * 1024)


def hash_valido(guardado: str) -> bool:
    m = _FORMATO.fullmatch(guardado)
    if not m:
        return False
    n, r, p = map(int, m.groups()[:3])
    return 2 ** 14 <= n <= 2 ** 16 and n & (n - 1) == 0 and r == 8 and p == 1


def verificar(clave: str, guardado: str) -> bool:
    _, n, r, p, sal, esperado = guardado.split(":")
    return hmac.compare_digest(_derivar(clave, _de_b64(sal), int(n), int(r), int(p)), _de_b64(esperado))


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


class Bloqueado(Exception):
    pass


class Acceso:
    def __init__(self, almacen: Almacen, usuario: str, clave_hash: str):
        self.almacen, self.usuario, self.clave_hash = almacen, usuario, clave_hash
        self.credencial = _sha(f"{usuario}\n{clave_hash}")  # cambiar la contraseña cierra las sesiones
        self._turno = asyncio.Lock()  # de a uno: ni ráfagas de memoria ni carreras en el conteo

    @staticmethod
    def origen(ip: str) -> str:
        """Agrupa IPv6 por /64: una sola conexión tiene millones de direcciones."""
        try:
            dir_ = ipaddress.ip_address(ip)
        except ValueError:
            return "desconocido"
        if dir_.version == 6 and dir_.ipv4_mapped:
            return str(dir_.ipv4_mapped)
        return str(ipaddress.ip_network(f"{dir_}/64", strict=False)) if dir_.version == 6 else str(dir_)

    async def entrar(self, usuario: str, clave: str, ip: str) -> str | None:
        """Devuelve el token de sesión, None si los datos están mal, o lanza Bloqueado."""
        origen, a = self.origen(ip), self.almacen
        async with self._turno:
            limite = iso(a.reloj() - VENTANA)
            with a.tx() as cx:
                cx.execute("DELETE FROM intentos WHERE creado<?", (limite,))
                if cx.execute("SELECT count(*) FROM intentos WHERE origen=?", (origen,)).fetchone()[0] >= MAX_INTENTOS:
                    raise Bloqueado
                cx.execute("INSERT INTO intentos VALUES (?,?)", (origen, a.ahora()))
            clave_ok = await asyncio.to_thread(verificar, clave[:1024], self.clave_hash)
            usuario_ok = hmac.compare_digest(usuario.strip().lower().encode(), self.usuario.lower().encode())
            if not (clave_ok and usuario_ok):
                return None
            token = secrets.token_urlsafe(32)
            with a.tx() as cx:
                cx.execute("DELETE FROM intentos WHERE origen=?", (origen,))
                cx.execute("DELETE FROM sesiones WHERE vence<?", (a.ahora(),))
                cx.execute("INSERT INTO sesiones VALUES (?,?,?,?,?)",
                           (_sha(token), self.usuario, secrets.token_urlsafe(32), self.credencial,
                            iso(a.reloj() + DURACION)))
            return token

    def sesion(self, token: str | None) -> dict | None:
        if not token:
            return None
        with self.almacen._conexion() as cx:
            f = cx.execute("SELECT * FROM sesiones WHERE token_sha=? AND vence>? AND credencial=?",
                           (_sha(token), self.almacen.ahora(), self.credencial)).fetchone()
        return dict(f) if f else None

    def salir(self, token: str) -> None:
        with self.almacen.tx() as cx:
            cx.execute("DELETE FROM sesiones WHERE token_sha=?", (_sha(token),))
