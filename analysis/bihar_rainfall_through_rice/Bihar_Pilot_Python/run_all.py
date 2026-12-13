"""Rebuild the data, result tables and figures from the packaged inputs."""
from pathlib import Path
import subprocess
import sys

here=Path(__file__).resolve().parent
for script in ('build_panel.py','analyze.py','bihar_correlations.py','bihar_bayesian_diagram.py'):
    subprocess.run([sys.executable,str(here/script)],cwd=here,check=True)
