# Mejoras Gemini 6h + Dashboard Live

Este parche deja el proyecto sin OpenAI y con un runner Gemini-only.

## Archivos principales

- `scripts/enrich_gemini_6h.py`: intenta completar 50 reviews confirmadas con Gemini.
- `scripts/run_gemini_6h.ps1`: wrapper PowerShell para correr hasta 6 horas.
- `reviews_api/app/main.py`: dashboard live sin OpenAI.
- `docker-compose.grupo5.yml`: monta `./data` dentro del contenedor para ver progreso en vivo.

## Importante

El script no puede saltarse cuotas reales de Gemini. Si todos los modelos llegan a RPD/RPM, esperará y seguirá intentando hasta que termine la ventana indicada. Para aprovechar modelos con cuota disponible, usa una lista de modelos.

## Comando recomendado

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
.\scripts\run_gemini_6h.ps1 -MaxHours 6 -DelaySeconds 8 -Target 50 -RetriesPerModel 2
```

## Dashboard

```text
http://localhost:8020/dashboard
http://localhost:8020/api/dashboard
http://localhost:8020/debug/paths
```