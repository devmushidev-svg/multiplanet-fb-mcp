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
from typing import TYPE_CHECKING

from .datos import iso

if TYPE_CHECKING:
    from .pedidos import Pedidos

N, R, P = 2 ** 14, 8, 1          # ~16 MB por intento: suficiente y seguro para una VM chica
DURACION = timedelta(days=7)
DURACION_EQUIPO = timedelta(days=180)  # quien entra por el enlace no vuelve a buscarlo cada semana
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
    """Entran el dueño (usuario y contraseña del servidor) y el equipo (los crea el dueño; solo ven pedidos)."""

    def __init__(self, base: Pedidos, usuario: str, clave_hash: str):
        self.base, self.usuario, self.clave_hash = base, usuario, clave_hash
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

    def es_dueno(self, nombre: str) -> bool:
        return hmac.compare_digest(" ".join(nombre.split()).lower().encode(), self.usuario.lower().encode())

    def _cuenta(self, nombre: str) -> tuple[str, str] | None:
        if self.es_dueno(nombre):
            return self.usuario, self.clave_hash
        u = self.base.usuario(nombre)
        return (u["nombre"], u["clave_hash"]) if u else None

    async def entrar(self, usuario: str, clave: str, ip: str) -> str | None:
        """Devuelve el token de sesión, None si los datos están mal, o lanza Bloqueado."""
        origen, b = self.origen(ip), self.base
        async with self._turno:
            limite = iso(b.reloj() - VENTANA)
            with b.tx() as cx:
                cx.execute("DELETE FROM intentos WHERE creado<?", (limite,))
                if cx.execute("SELECT count(*) FROM intentos WHERE origen=?", (origen,)).fetchone()[0] >= MAX_INTENTOS:
                    raise Bloqueado
                cx.execute("INSERT INTO intentos VALUES (?,?)", (origen, b.ahora()))
            cuenta = self._cuenta(usuario[:80])
            # Con un usuario que no existe se hace el mismo trabajo, para no delatar cuáles existen.
            clave_ok = await asyncio.to_thread(verificar, clave[:1024], cuenta[1] if cuenta else self.clave_hash)
            if not (clave_ok and cuenta):
                return None
            with b.tx() as cx:
                cx.execute("DELETE FROM intentos WHERE origen=?", (origen,))
            return self._abrir(cuenta[0], _credencial(*cuenta), DURACION)

    def _abrir(self, usuario: str, credencial: str, dura: timedelta) -> str:
        token, b = secrets.token_urlsafe(32), self.base
        with b.tx() as cx:
            cx.execute("DELETE FROM sesiones WHERE vence<?", (b.ahora(),))
            cx.execute("INSERT INTO sesiones VALUES (?,?,?,?,?)",
                       (_sha(token), usuario, secrets.token_urlsafe(32), credencial, iso(b.reloj() + dura)))
        return token

    def enlace_ok(self, secreto: str) -> bool:
        return hmac.compare_digest(_sha(secreto), _sha(self.base.enlace()))

    def entrar_por_enlace(self, secreto: str, nombre: str) -> str | None:
        """El equipo entra sin contraseña: el enlace hace de llave. Al dueño no le sirve: su cuenta puede publicar."""
        cuenta = None if not self.enlace_ok(secreto) or self.es_dueno(nombre) else self._cuenta(nombre[:80])
        return self._abrir(cuenta[0], _credencial(cuenta[0], cuenta[1] + secreto), DURACION_EQUIPO) if cuenta else None

    def sesion(self, token: str | None) -> dict | None:
        """Cambiar la contraseña o el enlace, o quitar a alguien del equipo, cierra sus sesiones."""
        if not token:
            return None
        with self.base._conexion() as cx:
            f = cx.execute("SELECT * FROM sesiones WHERE token_sha=? AND vence>?",
                           (_sha(token), self.base.ahora())).fetchone()
        cuenta = f and self._cuenta(f["usuario"])
        if not cuenta:
            return None
        dueno = self.es_dueno(f["usuario"])
        if f["credencial"] != _credencial(*cuenta) and (dueno or f["credencial"] != _credencial(cuenta[0], cuenta[1] + self.base.enlace())):
            return None
        return dict(f) | {"dueno": dueno}

    def salir(self, token: str) -> None:
        with self.base.tx() as cx:
            cx.execute("DELETE FROM sesiones WHERE token_sha=?", (_sha(token),))


def _credencial(usuario: str, clave_hash: str) -> str:
    return _sha(f"{usuario}\n{clave_hash}")
