import os
import shutil
import subprocess
import sys
from pathlib import Path

from .paths import DATA, ROOT

TABLES = DATA / "tables"


def build():
    TABLES.mkdir(parents=True, exist_ok=True)
    dbt = shutil.which("dbt", path=str(Path(sys.executable).parent)) or "dbt"
    folder = str(ROOT / "warehouse")
    environment = os.environ | {"PRECALL_DATA": DATA.as_posix(), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    subprocess.run([dbt, "--no-use-colors", "--quiet", "build", "--project-dir", folder, "--profiles-dir", folder],
                   env=environment, cwd=folder, check=True)
