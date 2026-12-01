"""Prepara todo lo necesario para el dashboard con un solo comando.

    py preparar_demo.py

1. Genera el dataset (data/raw)
2. Entrena el modelo v1 (configuración EP1) y el v2 (producción)
3. Ejecuta las pruebas y guarda el reporte para el dashboard (results/junit.xml)
Después:  cd api  y  py -m uvicorn app.main:app --port 8000  →  abrir http://localhost:8000
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def paso(titulo, args):
    print(f"\n=== {titulo} ===", flush=True)
    r = subprocess.run([PY, *args], cwd=ROOT)
    if r.returncode != 0 and "pytest" not in args:
        sys.exit(f"Falló: {titulo}")


paso("1/4 Generando dataset", ["data/generate_dataset.py", "--out", "data/raw"])
paso("2/4 Entrenando modelo v1 (configuración EP1)",
     ["training/train.py", "--lr", "0.01", "--n-epochs", "20", "--reg", "0.05", "--pop-weight", "0",
      "--version", "v1-ep1", "--model-dir", "artifacts/model_v1"])
paso("3/4 Entrenando modelo v2 (producción)", ["training/train.py", "--version", "v2-hybrid", "--model-dir", "artifacts/model"])
paso("4/4 Ejecutando pruebas", ["-m", "pytest", "-q", "--junitxml=results/junit.xml"])
print("\nListo. Ahora ejecuta:\n   cd api\n   py -m uvicorn app.main:app --port 8000\n"
      "y abre en el navegador:  http://localhost:8000")
