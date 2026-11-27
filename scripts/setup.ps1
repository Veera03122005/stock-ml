$ErrorActionPreference = "Stop"
python -m pip install -r requirements.txt
python -c "from backend.db import init_db; init_db()"
