import sys
from pathlib import Path

# Los laboratorios se importan como paquetes (sistema_experto.motor_inferencia):
# se añade su carpeta padre al path, se invoque pytest desde donde se invoque.
sys.path.insert(0, str(Path(__file__).resolve().parent))
