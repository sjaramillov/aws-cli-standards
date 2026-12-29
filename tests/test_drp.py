"""Casos sintéticos del ejercicio de continuidad. Sin credenciales ni red."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EJEMPLO = ROOT / "examples" / "drp" / "ensayo.json"


class EnsayoDRP(unittest.TestCase):
    def setUp(self):
        self.datos = json.loads(EJEMPLO.read_text(encoding="utf-8"))

    def comprobar(self, codigo, texto, entrada=None):
        resultado = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "verificar_drp.py"), "/dev/stdin"],
            input=entrada if entrada is not None else json.dumps(self.datos),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(resultado.returncode, codigo, resultado.stderr or resultado.stdout)
        self.assertIn(texto, resultado.stdout)

    def test_reintento_con_mismo_resultado(self):
        self.comprobar(0, "confirmadas_únicas=3")

    def test_limite_inclusivo(self):
        self.datos["verificacion_final"] = "2026-01-10T12:15:00Z"
        self.comprobar(0, "recuperación=900s")
        self.datos["verificacion_final"] = "2026-01-10T12:15:01Z"
        self.comprobar(1, "recuperación=901s")

    def test_cantidad_igual_pero_diferentes_ids(self):
        self.datos["recuperadas"][0][0] = "op-ajena"
        self.comprobar(1, "faltantes=1 alteradas=0 extras=1")

    def test_perdida_y_modificacion(self):
        self.datos["recuperadas"].pop()
        self.datos["recuperadas"][0][1] = "otro"
        self.comprobar(1, "faltantes=1 alteradas=1")

    def test_duplicado_en_destino(self):
        self.datos["recuperadas"].append(self.datos["recuperadas"][0])
        self.comprobar(2, "duplicados")

    def test_mismo_id_distinto_contenido(self):
        self.datos["confirmadas"].append(["op-01", "otro"])
        self.comprobar(2, "contradictorias")

    def test_no_aprobar_sin_evidencia(self):
        self.datos["confirmadas"] = []
        self.comprobar(2, "sin confirmaciones")
        self.comprobar(2, "campo repetido", '{"impacto":1,"impacto":2}')

    def test_falta_continuidad_o_slo(self):
        self.datos["estable_desde"] = "2026-01-10T12:09:31Z"
        self.comprobar(1, "ventana=119s")
        self.datos["estable_desde"] = "2026-01-10T12:09:30Z"
        self.datos["slo_cumplido_en_b"] = False
        self.comprobar(1, "SLO_B=False")

    def test_hitos_invalidos(self):
        self.datos["decision"] = self.datos["impacto"]
        self.comprobar(2, "orden")

    def test_resultado_incierto(self):
        self.datos["pendientes"] = ["op-04"]
        self.comprobar(1, "pendientes=1")


if __name__ == "__main__":
    unittest.main()
