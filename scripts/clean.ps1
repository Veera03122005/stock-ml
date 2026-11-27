$ErrorActionPreference = "Stop"
Remove-Item -Force -ErrorAction SilentlyContinue smartstock.db*
Remove-Item -Force -ErrorAction SilentlyContinue models_store\*.joblib, models_store\metadata.json
Remove-Item -Force -ErrorAction SilentlyContinue results\tables\*.csv, results\charts\*.png, results\RESULTS.md
