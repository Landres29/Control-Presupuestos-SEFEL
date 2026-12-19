"""Comprueba la distribución extraída sin modificar la aplicación a publicar."""
import os
from pathlib import Path
import sys
import tempfile

raiz = Path(sys.executable).resolve().parent.parent.parent
assert (raiz / "SEFEL.exe").is_file()
from sesion_gui import ServidorPropio
from configuracion_inicio import leer, preparar
from conexion_inicio import esperar_conexion
modo, env = preparar(raiz, leer(raiz))
assert modo == "servidor" and env["SEFEL_INICIO_AUTOMATICO"] == "1"
os.environ.update(env)
from sefel import cliente_api as api
from respaldos import verificar_integridad
print("Iniciando distribución portátil desde su directorio extraído.", flush=True)
propio = ServidorPropio(raiz, env)
try:
    assert esperar_conexion("127.0.0.1", raiz / "certificado_SEFEL.pem",
                             proceso=propio.proceso, plazo=75), "Los tres servicios no respondieron"
    for usuario, rol in (("admin", "administrador"), ("gerencia", "gerencia")):
        try:
            assert api.login(usuario, "123") == rol, "Rol inválido"
            assert isinstance(api.obtener_obras(), list), "Consulta de obras inválida"
            print("Acceso y consulta verificados:", rol, flush=True)
        finally:
            api.logout()
finally:
    try:
        propio.detener(print)
    except Exception:
        for nombre in ("servidor_inicio.log", "servidor_consola.log"):
            p = raiz / nombre
            if p.is_file():
                print(p.read_text(encoding="utf-8", errors="replace")[-8000:])
        raise
assert verificar_integridad(raiz / "servidor.db")
import respaldos
with tempfile.TemporaryDirectory() as temporal:
    respaldos.CARPETA_RESPALDOS = Path(temporal)
    copia = respaldos.crear_respaldo_protegido()
    assert copia.is_file()
print("Arranque HTTPS, Administración, Gerencia, integridad, respaldo cifrado y cierre del servidor verificados.")
