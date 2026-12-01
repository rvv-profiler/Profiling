#!/usr/bin/env bash

# Lanza la generacion de figuras para TODOS los JSON de resultados/ y, al
# final, las figuras globales y el ranking de instrucciones. No recibe
# argumentos: recorre todo el arbol de resultados/ y replica su estructura
# bajo output/individuales/:
#
#   resultados/<carpeta>/<app>.json -> output/individuales/<carpeta>/<APP>/<region>/*.png

set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"

# Dependencias Python locales (numpy, matplotlib) si existen en python_libs/
if [ -d "$SCRIPT_DIR/python_libs" ]; then
	export PYTHONPATH="$SCRIPT_DIR/python_libs${PYTHONPATH:+:$PYTHONPATH}"
fi
export MPLCONFIGDIR="${MPLCONFIGDIR:-${TMPDIR:-/tmp}/mplconfig}"

RESULTADOS="$ROOT_DIR/resultados"
GEN_FIGURES="$ROOT_DIR/rave-ext/utils/figures/generate_figures.py"

if [ ! -d "$RESULTADOS" ]; then
	echo "Error: '$RESULTADOS' no es un directorio valido." >&2
	exit 1
fi

mapfile -t JSONS < <(find "$RESULTADOS" -name '*.json' | sort)
if [ ${#JSONS[@]} -eq 0 ]; then
	echo "Error: no hay JSON en '$RESULTADOS'." >&2
	exit 1
fi

echo "Procesando ${#JSONS[@]} JSON de $RESULTADOS ..."

for archivo in "${JSONS[@]}"; do
	# Carpeta relativa del JSON respecto a resultados/: replica la estructura
	rel_dir=$(dirname "${archivo#$RESULTADOS/}")
	dir_figuras="$SCRIPT_DIR/output/individuales/$rel_dir"
	mkdir -p "$dir_figuras"
	echo "Procesando: $archivo"
	python3 "$GEN_FIGURES" -o "$dir_figuras" "$archivo"
done

echo "Generando figuras globales..."
python3 "$SCRIPT_DIR/grafica_ocupacion_vl.py" || echo "Error al generar figura de ocupacion de VL" >&2
python3 "$SCRIPT_DIR/grafica_escalabilidad_vlen.py" || echo "Error al generar figuras de escalabilidad VLEN" >&2

echo "Generando ranking de instrucciones..."
python3 "$SCRIPT_DIR/ranking_instrucciones.py" || echo "Error al generar el ranking" >&2

echo "Procesamiento completado."
