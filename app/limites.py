"""Límite simple de usos por IP, en memoria (se reinicia si el servidor se reinicia)."""
from __future__ import annotations

import time
from collections import defaultdict, deque


class LimitePorIP:
    def __init__(self, max_peticiones: int = 40, ventana_s: int = 3600):
        self.max_peticiones = max_peticiones
        self.ventana_s = ventana_s
        self._usos: dict[str, deque] = defaultdict(deque)

    def permitir(self, ip: str) -> bool:
        ahora = time.monotonic()
        usos = self._usos[ip]
        while usos and ahora - usos[0] > self.ventana_s:
            usos.popleft()
        if len(usos) >= self.max_peticiones:
            return False
        usos.append(ahora)
        return True

    def reiniciar(self) -> None:
        self._usos.clear()
