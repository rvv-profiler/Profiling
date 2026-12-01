#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
grafica_escalabilidad_vlen.py

Genera el análisis de Escalabilidad e Iteraciones Vectoriales según VLEN (Capítulo 3 / Análisis Arquitectónico):
Requiere trazas con schema_version >= 2.0.1 (que contienen counters.global_stats.vlen_scalability_iters).

Genera dos tipos de análisis:
  1. Heatmaps (Benchmark x VLEN_BINS) de porcentaje de iteraciones restantes respecto a 4k (100% -> 3.125%),
     uno por cada escala de problema (tiny, small, medium, large) o los 4 en una figura multipanel.
  2. Curvas de escalado (Line Plot log2 en X e Y): Factor de reducción de iteraciones (Iters_4k / Iters_VLEN, 1x a 32x)
     frente a la diagonal ideal y=x, agrupando / distinguiendo por tamaño de problema.

Uso:
    python3 analisis/grafica_escalabilidad_vlen.py [opciones]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
LIBS_DIR = BASE_DIR / "python_libs"
if LIBS_DIR.is_dir():
    sys.path.insert(0, str(LIBS_DIR))

os.environ.setdefault("MPLCONFIGDIR", os.path.join(os.environ.get("TMPDIR", "/tmp"), "mplconfig"))
os.environ.setdefault("MPLBACKEND", "Agg")

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as ticker
    from matplotlib.colors import LinearSegmentedColormap
    import numpy as np
except ImportError as exc:
    sys.exit(f"Error al importar matplotlib/numpy: {exc}")

TAMANOS_ORDEN = ("tiny", "small", "medium", "large")
VLEN_BINS = ("4096", "8192", "16384", "32768", "65536", "131072")
VLEN_NUMS = [4096, 8192, 16384, 32768, 65536, 131072]
VLEN_LABELS = ("4k", "8k", "16k", "32k", "64k", "128k")

COLORES_TAMANOS = {
    "tiny": "#3b82f6",     # Azul
    "small": "#10b981",    # Verde
    "medium": "#f59e0b",   # Ámbar
    "large": "#ef4444",    # Rojo
}

LINESTYLES_BENCHMARKS = [
    "-", "--", "-.", ":",
    (0, (3, 1, 1, 1)), (0, (5, 2)), (0, (1, 1)), (0, (3, 5, 1, 5)),
    (0, (3, 1, 1, 1, 1, 1)), (0, (5, 1)), (0, (3, 2)), (0, (2, 2))
]
MARKERS_BENCHMARKS = ["o", "s", "^", "D", "v", "<", ">", "p", "*", "h", "X", "d"]


def buscar_directorio_resultados(input_dir: str | None) -> Path:
    """Localiza el directorio de resultados de RiVEC."""
    if input_dir:
        p = Path(input_dir).resolve()
        if p.is_dir():
            if not any(p.glob("*/*.json")) and (p / "rivec").is_dir():
                return (p / "rivec").resolve()
            return p
        sys.exit(f"Error: El directorio indicado '{input_dir}' no existe.")

    candidatos = [
        BASE_DIR.parent / "resultados" / "rivec",
        Path.cwd() / "resultados" / "rivec",
        BASE_DIR / "resultados" / "rivec",
        BASE_DIR.parent / "resultados",
        Path.cwd() / "resultados",
        BASE_DIR / "resultados",
    ]
    for c in candidatos:
        if c.is_dir() and any(c.glob("*/*.json")):
            return c.resolve()

    sys.exit("Error: No se encontró el directorio 'resultados/' con archivos JSON.")


def version_valida(version_str: str) -> bool:
    """Verifica si schema_version es >= 2.0.1."""
    if not version_str:
        return False
    partes = version_str.strip().split(".")
    try:
        nums = [int(p) for p in partes]
        while len(nums) < 3:
            nums.append(0)
        return (nums[0], nums[1], nums[2]) >= (2, 0, 1)
    except Exception:
        return False


def extraer_datos_vlen(json_path: Path) -> dict[str, object]:
    """Extrae la información de escalabilidad VLEN del JSON."""
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"[AVISO] No se pudo leer '{json_path}': {e}", file=sys.stderr)
        return {"schema_version": "", "vlen_iters": None}

    schema_version = str(data.get("schema_version", ""))
    regions = data.get("regions", [])
    if not regions:
        return {"schema_version": schema_version, "vlen_iters": None}

    region = next((r for r in regions if r.get("name") == "GLOBAL_REGION"), regions[0])
    counters = region.get("counters", {})
    gs = counters.get("global_stats", {})

    vlen_iters = gs.get("vlen_scalability_iters", None)
    if isinstance(vlen_iters, dict):
        iters_dict = {k: float(vlen_iters.get(k, 0.0)) for k in VLEN_BINS}
    else:
        iters_dict = None

    return {
        "schema_version": schema_version,
        "vlen_iters": iters_dict,
    }


def cargar_datos(dir_resultados: Path) -> tuple[dict[str, dict[str, dict[str, float]]], list[str], int]:
    """
    Carga todos los JSONs organizados por [benchmark][tamaño] = {bin: iters}.
    Retorna (datos, lista_archivos_incompatibles, total_archivos).
    """
    patron = dir_resultados / "*" / "*.json"
    archivos = sorted(glob.glob(str(patron)))
    if not archivos:
        sys.exit(f"Error: No se encontraron archivos JSON en '{patron}'.")

    datos: dict[str, dict[str, dict[str, float]]] = {}
    incompatibles: list[str] = []
    total_archivos = 0

    for archivo in archivos:
        p = Path(archivo)
        size = p.parent.name
        bench = p.stem

        if size not in TAMANOS_ORDEN:
            continue

        total_archivos += 1
        res = extraer_datos_vlen(p)
        v = str(res["schema_version"])
        iters = res["vlen_iters"]

        if not version_valida(v) or iters is None:
            incompatibles.append(f"{bench}/{size} (version='{v}')")
            continue

        if bench not in datos:
            datos[bench] = {}
        datos[bench][size] = iters

    return datos, incompatibles, total_archivos


# ==============================================================================
# FIGURA 1: HEATMAPS DE PORCENTAJE DE ITERACIONES RESTANTES RESPECTO A 4K
# ==============================================================================
def generar_heatmaps_vlen(
    datos: dict[str, dict[str, dict[str, float]]],
    ruta_salida: Path,
    dpi: int = 300,
) -> None:
    """
    Genera 4 heatmaps (uno por tamaño de problema) mostrando el % de iteraciones restantes
    respecto a 4k (100% en 4k hasta el valor marginal en 128k).
    """
    benchmarks = sorted(datos.keys())
    if not benchmarks:
        print("[AVISO] No hay benchmarks para graficar heatmaps.")
        return

    n_bench = len(benchmarks)

    # Colormap: De cálido/oscuro (100% iteraciones restantes) a frío/claro (bajas iteraciones restantes)
    # Por ejemplo, de #b91c1c (rojo 100%) pasando por naranja/amarillo hasta #38bdf8 / #f0fdf4 (verde claro / cyan)
    colores = ["#0284c7", "#38bdf8", "#fde047", "#f97316", "#ef4444", "#991b1b"]
    cm = LinearSegmentedColormap.from_list("iter_reduction", colores, N=256)

    fig, axes = plt.subplots(2, 2, figsize=(18.0, 13.0))
    axes_flat = axes.flatten()

    for idx, size in enumerate(TAMANOS_ORDEN):
        ax = axes_flat[idx]

        matriz = np.zeros((n_bench, len(VLEN_BINS)))
        texto_celdas = []

        for r, b in enumerate(benchmarks):
            fila_txt = []
            d_size = datos.get(b, {}).get(size, {})
            base_4k = d_size.get("4096", 0.0)

            for c, bin_k in enumerate(VLEN_BINS):
                val_iters = d_size.get(bin_k, 0.0)
                if base_4k > 0:
                    pct = (val_iters / base_4k) * 100.0
                else:
                    pct = 0.0
                matriz[r, c] = pct

                if base_4k > 0:
                    txt = f"{pct:.1f}%"
                else:
                    txt = "N/A"
                fila_txt.append(txt)
            texto_celdas.append(fila_txt)

        im = ax.imshow(matriz, cmap=cm, vmin=0.0, vmax=100.0, aspect="auto")

        # Ticks y etiquetas
        ax.set_xticks(np.arange(len(VLEN_BINS)))
        ax.set_xticklabels(VLEN_LABELS, fontsize=10.5, fontweight="bold")
        ax.set_yticks(np.arange(n_bench))
        ax.set_yticklabels(benchmarks, fontsize=10, fontweight="bold")

        ax.set_xlabel("VLEN (Hardware)", fontsize=10.5, fontweight="bold", labelpad=6)
        ax.set_title(f"Escala de Problema: {size.upper()}", fontsize=12, fontweight="bold", pad=10)

        # Anotación en cada celda
        for r in range(n_bench):
            for c in range(len(VLEN_BINS)):
                val_pct = matriz[r, c]
                # Contraste de texto
                color_texto = "white" if (val_pct > 65.0 or val_pct < 15.0) else "black"
                ax.text(
                    c, r, texto_celdas[r][c],
                    ha="center", va="center",
                    color=color_texto,
                    fontsize=8.5,
                    fontweight="bold"
                )

        # Barra de color individual sutil
        cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.ax.tick_params(labelsize=8.5)
        cbar.set_label("% Iteraciones Restantes (vs 4k)", fontsize=9, fontweight="bold")

    fig.suptitle(
        "Heatmap de Reducción de Iteraciones Vectoriales según VLEN (Iter_VLEN / Iter_4k)\n"
        "Identificación de Puntos de Saturación ('Knee Points') en RiVEC",
        fontsize=14,
        fontweight="bold",
        y=0.98,
    )

    plt.tight_layout(rect=[0, 0.02, 1, 0.96])
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(ruta_salida, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] Heatmaps de escalabilidad VLEN guardados en: {ruta_salida}")


# ==============================================================================
# FIGURA 2: CURVAS DE ESCALADO (LINE PLOT) - SPEEDUP TEÓRICO (ITERS_4K / ITERS_VLEN)
# ==============================================================================
def generar_curvas_escalado_vlen(
    datos: dict[str, dict[str, dict[str, float]]],
    ruta_salida: Path,
    dpi: int = 300,
) -> None:
    """
    Genera un panel de curvas de escalado (Line Plot con escala log2 en ambos ejes).
    Muestra el factor de reducción de iteraciones (Iters_4k / Iters_VLEN de 1x a 32x)
    comparado con la diagonal ideal de aceleración y=x.
    Se generan 4 subplots (uno por tamaño) donde cada benchmark tiene su curva identificada.
    """
    benchmarks = sorted(datos.keys())
    if not benchmarks:
        print("[AVISO] No hay benchmarks para graficar curvas de escalabilidad.")
        return

    fig, axes = plt.subplots(2, 2, figsize=(17.0, 13.0), sharey=True)
    axes_flat = axes.flatten()

    x_vals = VLEN_NUMS
    speedup_ideal = [v / 4096.0 for v in x_vals]  # [1, 2, 4, 8, 16, 32]

    # Diccionario de estilos fijos por benchmark para consistencia
    bench_styles = {}
    for i, b in enumerate(benchmarks):
        bench_styles[b] = {
            "marker": MARKERS_BENCHMARKS[i % len(MARKERS_BENCHMARKS)],
            "ls": LINESTYLES_BENCHMARKS[i % len(LINESTYLES_BENCHMARKS)],
        }

    for idx, size in enumerate(TAMANOS_ORDEN):
        ax = axes_flat[idx]

        # Línea de aceleración ideal (y = x / 4096)
        ax.plot(
            x_vals,
            speedup_ideal,
            color="#0f172a",
            linestyle="--",
            linewidth=2.2,
            label="Ideal (Lineal $y=x$)",
            zorder=3,
        )

        color_base = COLORES_TAMANOS[size]

        for b in benchmarks:
            d_size = datos.get(b, {}).get(size, {})
            base_4k = d_size.get("4096", 0.0)

            if base_4k <= 0:
                continue

            y_vals = []
            for bin_k in VLEN_BINS:
                it = d_size.get(bin_k, 0.0)
                sp = (base_4k / it) if it > 0 else 1.0
                y_vals.append(sp)

            style = bench_styles[b]
            ax.plot(
                x_vals,
                y_vals,
                label=b,
                color=color_base,
                marker=style["marker"],
                markersize=6.5,
                linestyle=style["ls"],
                linewidth=1.5,
                alpha=0.88,
                zorder=4,
            )

        ax.set_xscale("log", base=2)
        ax.set_yscale("log", base=2)
        ax.set_xticks(x_vals)
        ax.set_xticklabels(VLEN_LABELS, fontsize=10.5, fontweight="bold")

        ax.set_ylim(0.85, 40.0)
        ax.set_yticks(speedup_ideal)
        ax.set_yticklabels([f"{int(s)}x" for s in speedup_ideal], fontsize=10, fontweight="bold")

        ax.set_xlabel("VLEN en Bits (Hardware)", fontsize=10.5, fontweight="bold", labelpad=6)
        if idx % 2 == 0:
            ax.set_ylabel("Factor de Reducción de Iteraciones (Speedup vs 4k)", fontsize=10.5, fontweight="bold", labelpad=8)

        ax.set_title(f"Escala de Problema: {size.upper()} (Base color: {size})", fontsize=12, fontweight="bold", pad=10)
        ax.grid(True, which="both", linestyle=":", alpha=0.55, zorder=0)

        # Leyenda en cada panel
        ax.legend(
            loc="upper left",
            fontsize=8.0,
            ncol=2,
            framealpha=0.92,
            edgecolor="#cbd5e1"
        )

    fig.suptitle(
        "Curvas de Escalabilidad Vectorial: Reducción de Iteraciones vs. VLEN\n"
        "(Distancia a la diagonal ideal cuantifica la subutilización por AVL corto / stripmining)",
        fontsize=14,
        fontweight="bold",
        y=0.98,
    )

    plt.tight_layout(rect=[0, 0.02, 1, 0.96])
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(ruta_salida, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] Curvas de escalabilidad VLEN guardadas en: {ruta_salida}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generador de análisis de escalabilidad de VLEN (Heatmaps y Curvas de Reducción) a partir de trazas 2.0.1+"
    )
    parser.add_argument(
        "-i", "--input-dir",
        default=None,
        help="Directorio base de resultados (por defecto: ./resultados o ../resultados)",
    )
    parser.add_argument(
        "--output-heatmap",
        default=str(BASE_DIR / "output" / "globales" / "heatmap_vlen_escalabilidad.png"),
        help="Ruta del heatmap de escalabilidad (.png) (por defecto: output/globales/heatmap_vlen_escalabilidad.png)",
    )
    parser.add_argument(
        "--output-curvas",
        default=str(BASE_DIR / "output" / "globales" / "curvas_vlen_escalabilidad.png"),
        help="Ruta del gráfico de líneas de escalabilidad (.png) (por defecto: output/globales/curvas_vlen_escalabilidad.png)",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Resolución DPI de las imágenes (por defecto: 300)",
    )

    args = parser.parse_args()

    dir_resultados = buscar_directorio_resultados(args.input_dir)
    print(f"Leyendo archivos JSON desde: {dir_resultados}/*/*.json")

    datos, incompatibles, total_archivos = cargar_datos(dir_resultados)

    if incompatibles:
        print(
            f"[INFO] Comprobación de compatibilidad de esquema:\n"
            f"       Se requiere schema_version >= '2.0.1' con 'vlen_scalability_iters'.\n"
            f"       Actualmente {len(incompatibles)}/{total_archivos} archivos son de versiones anteriores sin estos contadores.",
            file=sys.stderr,
        )

    if not datos:
        print(
            "[AVISO] No se encontraron archivos con formato 2.0.1+ que contengan 'vlen_scalability_iters'.\n"
            "        Se omitirá la generación de figuras hasta que se ejecute la nueva versión del profiler.",
            file=sys.stderr,
        )
        return

    ruta_heatmap = Path(args.output_heatmap).resolve()
    generar_heatmaps_vlen(datos, ruta_heatmap, dpi=args.dpi)

    ruta_curvas = Path(args.output_curvas).resolve()
    generar_curvas_escalado_vlen(datos, ruta_curvas, dpi=args.dpi)


if __name__ == "__main__":
    main()
