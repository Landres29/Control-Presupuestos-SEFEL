"""Prueba aislada y reproducible de CP-017 (no usa datos reales).

Uso: python CP017_prueba_recuperacion.py RUTA_DE_LAS_FUENTES_SEFEL
Requiere el intérprete de desarrollo con cryptography. No abre los
servicios HTTPS ni ejecuta el archivo SEFEL.exe.
"""
from contextlib import closing
from datetime import datetime
import hashlib
import os
from pathlib import Path
import platform
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def comprobar(condicion, descripcion):
    if not condicion:
        raise AssertionError(descripcion)
    print("OK | " + descripcion, flush=True)


def obras(db):
    return sorted((fila[0], fila[1]) for fila in db.obtener_obras())


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Indique la ruta de Control_de_presupuestos.")
    fuentes = Path(sys.argv[1]).resolve(strict=True)
    for archivo in ("respaldos.py", "sefel/database.py", "sefel/cotizaciones.py"):
        if not (fuentes / archivo).is_file():
            raise SystemExit("No se encontró " + archivo)
    sys.path.insert(0, str(fuentes))
    import respaldos as respaldos
    from sefel import database as db
    from sefel.cotizaciones import crear_tablas_cotizaciones
    import cryptography

    print("CP-017 | Respaldo y restauración de SEFEL 3.1.6")
    try:
        fecha = datetime.now(ZoneInfo("America/Santiago"))
    except ZoneInfoNotFoundError:
        fecha = datetime.now().astimezone()
    print("Fecha de ejecución:", fecha.isoformat(timespec="seconds"))
    print("Entorno:", platform.platform())
    print("Python:", platform.python_version(), "| SQLite:", sqlite3.sqlite_version,
          "| cryptography:", cryptography.__version__)
    print("Modalidad: prueba de integración directa de las funciones del código.")
    print("No ejecuta la interfaz gráfica, el servidor HTTPS ni el instalador.")
    for nombre in ("respaldos.py", "sefel/database.py", "servidor/secretos.py"):
        print(f"SHA-256 {nombre}: {hashlib.sha256((fuentes/nombre).read_bytes()).hexdigest()}")

    with TemporaryDirectory(prefix="sefel-cp017-") as nombre:
        raiz = Path(nombre)
        central = raiz / "servidor.db"
        # Crear una base nueva, sin reutilizar ni copiar ninguna base existente.
        central.touch()
        with patch.dict(os.environ, {"SEFEL_DB_PATH": str(central),
                                    "SEFEL_PRIVADO": str(raiz / ".sefel-private")}), \
             patch.object(respaldos, "BASE_DIR", raiz), \
             patch.object(respaldos, "BASE_DATOS", central), \
             patch.object(respaldos, "CARPETA_RESPALDOS", raiz / "copias"):
            db.crear_base_datos()
            crear_tablas_cotizaciones()
            comprobar(respaldos.verificar_integridad(central), "Base ficticia inicial creada e íntegra")
            inicial_id = db.agregar_obra("Prueba antes del respaldo", "Obra ficticia CP-017")
            antes = obras(db)
            print("ANTES DEL RESPALDO:", antes)
            comprobar(antes == [(inicial_id, "Prueba antes del respaldo")],
                       "Existe exactamente la obra previa")

            copia = respaldos.crear_respaldo_protegido()
            comprobar(copia.is_file() and copia.suffix == ".sefel" and
                       copia.read_bytes().startswith(b"SEFEL1\n"),
                       "Se creó un archivo de respaldo cifrado .sefel")
            print("Archivo de prueba:", copia.name, "| Bytes:", copia.stat().st_size)

            posterior_id = db.agregar_obra("Prueba después del respaldo", "Obra ficticia CP-017")
            despues = obras(db)
            print("DESPUÉS DEL RESPALDO:", despues)
            comprobar(despues == [(inicial_id, "Prueba antes del respaldo"),
                                  (posterior_id, "Prueba después del respaldo")],
                       "La base activa contiene ambas obras antes de restaurar")

            previo = respaldos.recuperar_protegido(copia)
            comprobar(previo is not None and previo.is_file() and previo.suffix == ".sefel",
                       "La restauración conservó una copia cifrada de la base anterior")
            restaurado = obras(db)
            print("DESPUÉS DE RESTAURAR:", restaurado)
            comprobar(restaurado == antes,
                       "La obra previa conserva su ID y la obra posterior desaparece")
            comprobar(respaldos.verificar_integridad(central), "Base restaurada: estructura e integridad correctas")
            with closing(sqlite3.connect(central)) as c:
                print("PRAGMA integrity_check:", c.execute("PRAGMA integrity_check").fetchall())
                print("PRAGMA foreign_key_check:", c.execute("PRAGMA foreign_key_check").fetchall())

            # Prueba negativa complementaria: rechazo sin alterar los datos.
            corrupta = raiz / "copia_danada.sefel"
            original = copia.read_bytes()
            corrupta.write_bytes(original[:len(original)//2])
            huella = hashlib.sha256(central.read_bytes()).hexdigest()
            try:
                respaldos.recuperar_protegido(corrupta)
            except ValueError as error:
                print("Respaldo dañado rechazado:", error)
            else:
                raise AssertionError("Se aceptó indebidamente una copia dañada")
            comprobar(huella == hashlib.sha256(central.read_bytes()).hexdigest()
                       and obras(db) == antes, "Una copia dañada no modifica la base restaurada")

    print("RESULTADO: APROBADO para la prueba de restauración a nivel de código en este entorno.")
    if sys.platform == "win32":
        print("WINDOWS: la restauración directa terminó correctamente (sin reproducir WinError 32).")
        print("LIMITACIÓN: no se probó la interfaz gráfica ni un PC físico Windows 10/11.")
    else:
        print("LIMITACIÓN: la reproducción del error WinError 32 en Windows y la interfaz gráfica siguen sin verificarse.")
    print("Los archivos de prueba temporales fueron eliminados; no se utilizaron bases ni claves reales.")


if __name__ == "__main__":
    main()
