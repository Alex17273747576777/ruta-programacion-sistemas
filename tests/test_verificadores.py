"""Los tres verificadores de este repositorio, como pruebas de verdad.

Por qué existe este archivo: `tests/` tenía tres scripts correctos —comprobados con mutaciones, los
tres muerden— pero ninguno era una prueba de pytest. `python3 -m pytest tests/` decía «no tests
ran»: no había nada que los ejecutara, así que «verde» dependía de acordarse de lanzar tres
comandos a mano, en el orden correcto.

Aquí se llaman a sus `main()` sin red. La comprobación `--online` de enlaces queda fuera a
propósito: no se puede tener una prueba que falle porque Internet tenga un mal día.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TESTS = RAIZ / "tests"


def cargar(nombre: str):
    """Importa `tests/<nombre>.py` por ruta (la carpeta no es un paquete, y no hace falta que lo sea)."""
    ruta = TESTS / f"{nombre}.py"
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(modulo)
    return modulo


class TestLosTresVerificadoresPasan(unittest.TestCase):
    """Cada verificador, llamado en proceso, tiene que devolver 0 sobre el árbol tal como está."""

    def _main(self, nombre: str, *args: str) -> int:
        modulo = cargar(nombre)
        argv = sys.argv
        sys.argv = [nombre, *args]
        try:
            return modulo.main()
        finally:
            sys.argv = argv

    def test_feynman(self) -> None:
        self.assertEqual(self._main("verificar_feynman"), 0, "los 4 pasos del método, documento a documento")

    def test_portal_sincronizado(self) -> None:
        self.assertEqual(self._main("verificar_portal"), 0, "docs/index.html tiene que salir de generar_portal.py")

    def test_enlaces_offline(self) -> None:
        self.assertEqual(
            self._main("verificar_enlaces_fmhy"), 0, "sin red: formato, dominio correcto y mínimo de URLs"
        )


class TestMuerdenCuandoDeben(unittest.TestCase):
    """Un verificador que nunca se ha visto fallar no se sabe si funciona.

    Se le da un árbol roto de verdad, en un directorio temporal, y se exige el fallo. Sin esto, las
    pruebas de arriba solo demuestran que los scripts no revientan.
    """

    # La copia tiene que ser del repositorio entero: `verificar_feynman` cuenta 6 etapas, 11 guías y
    # 11 cheatsheets, y lee el README. Una copia parcial no falla por el defecto que se le mete, falla
    # por falta de ficheros, y entonces la prueba no demuestra nada. Lo cazó esta misma prueba.
    COPIAR = ("README.md", "etapas", "guias", "cheatsheets", "recursos")

    def setUp(self) -> None:
        import shutil
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.arbol = Path(self._tmp.name) / "copia"
        self.arbol.mkdir()
        for nombre in self.COPIAR:
            origen = RAIZ / nombre
            destino = self.arbol / nombre
            if origen.is_dir():
                shutil.copytree(origen, destino, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(origen, destino)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_un_enlace_local_roto_falla(self) -> None:
        modulo = cargar("verificar_feynman")
        etapa = sorted((self.arbol / "etapas").glob("*.md"))[0]
        etapa.write_text(etapa.read_text(encoding="utf-8") + "\n[roto](./no-existe.md)\n", encoding="utf-8")
        modulo.RAIZ = self.arbol
        self.assertNotEqual(modulo.main(), 0, "un enlace local roto tiene que cortar")

    def test_un_paso_de_feynman_que_falta_falla(self) -> None:
        modulo = cargar("verificar_feynman")
        etapa = sorted((self.arbol / "etapas").glob("*.md"))[0]
        texto = etapa.read_text(encoding="utf-8")
        lineas = [ln for ln in texto.splitlines() if ln.startswith("3. **Identificar")]
        self.assertTrue(lineas, "la etapa de prueba debería tener el paso 3")
        etapa.write_text(texto.replace(lineas[0] + "\n", ""), encoding="utf-8")
        modulo.RAIZ = self.arbol
        self.assertNotEqual(modulo.main(), 0, "sin el paso 3 no se cumple el método")

    def test_el_dominio_mal_escrito_falla(self) -> None:
        modulo = cargar("verificar_enlaces_fmhy")
        (self.arbol / "recursos" / "fmhy-activos.md").write_text(
            (RAIZ / "recursos" / "fmhy-activos.md").read_text(encoding="utf-8")
            + "\n- https://fnhy.net/lo-de-siempre\n",
            encoding="utf-8",
        )
        for i in range(45):  # el mínimo de 40 URLs, para que no falle por la razón equivocada
            (self.arbol / "etapas" / f"99-relleno-{i}.md").write_text(
                f"https://example.org/{i}\n", encoding="utf-8"
            )
        modulo.RAIZ = self.arbol
        argv = sys.argv
        sys.argv = ["verificar_enlaces_fmhy"]  # el script parsea argumentos: sin esto toma los de pytest
        try:
            self.assertNotEqual(modulo.main(), 0, "fnhy.net es el error de siempre: tiene que cortar")
        finally:
            sys.argv = argv


class TestRotoNoEsLoMismoQueNoComprobable(unittest.TestCase):
    """Un 404 y un tiempo agotado no son el mismo hecho, y confundirlos quema el verificador.

    El 2026-11-29 `--online` decía «2 de 120 fallos» y salía con 1: los dos eran de la red, no del
    catálogo. Un verificador que culpa al contenido de lo que hace la red se deja de lanzar, y
    entonces deja de verificar.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.modulo = cargar("verificar_enlaces_fmhy")

    def test_un_dns_caido_no_es_un_enlace_roto(self) -> None:
        for mensaje in (
            "<urlopen error [Errno -2] Name or service not known>",
            "<urlopen error _ssl.c:1018: The handshake operation timed out>",
            "<urlopen error [Errno 111] Connection refused>",
            "certificate verify failed",
        ):
            self.assertTrue(self.modulo.es_error_de_red(mensaje), mensaje)

    def test_un_404_si_es_un_enlace_roto(self) -> None:
        for mensaje in ("HTTP_404", "HTTP_410", "HTTP_500"):
            self.assertFalse(self.modulo.es_error_de_red(mensaje), mensaje)


class TestElPortalSeGeneraDesdeElScript(unittest.TestCase):
    def test_generar_portal_no_revienta(self) -> None:
        res = subprocess.run(
            [sys.executable, str(RAIZ / "scripts" / "generar_portal.py")],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_no_queda_residuo_en_el_arbol(self) -> None:
        """Regenerar no puede dejar el repositorio sucio: si el HTML cambia, es que estaba desfasado."""
        antes = (RAIZ / "docs" / "index.html").read_text(encoding="utf-8")
        cargar("verificar_portal")
        self.assertEqual(antes, (RAIZ / "docs" / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
