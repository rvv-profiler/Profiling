# Análisis y generación de figuras

Scripts para procesar los JSON generados en `../resultados/` y producir figuras individuales, gráficas globales y rankings de instrucciones en `output/`.

## Instalación de dependencias

Se recomienda usar un entorno virtual de Python (`python3`) con las versiones fijadas en `requirements.txt`:

```bash
cd analisis
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

> **Nota:** `generar_figuras.sh` invoca `python3` directamente, por lo que sería necesario tener el entorno virtual activado (`source venv/bin/activate`) antes de ejecutarlo.

## Uso

### Pipeline completo

Genera todas las figuras individuales por benchmark/región, las figuras globales y el ranking de instrucciones:

```bash
./generar_figuras.sh
```

### Scripts individuales

También puedes ejecutar cada análisis global por separado (con el `venv` activado) de la siguiente manera:

```bash
python3 grafica_ocupacion_vl.py
python3 grafica_escalabilidad_vlen.py
python3 ranking_instrucciones.py
```

## Salidas

Los resultados se guardan bajo `output/` (`individuales/`, `globales/` y `ranking/`). Para consultar el detalle de cada fichero generado, véase [figuras_generadas.md](figuras_generadas.md).
