#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
grafica_ocupacion_vl.py

Genera el análisis global de Ocupación Vectorial Normalizada (Capítulo 3: VL y Ocupación Vectorial):
    rho = VL / VLMAX,  donde  VLMAX = LMUL * (VLEN / SEW)

Extrae los datos de resultados/*/*.json (12 benchmarks x 4 tamaños: tiny, small, medium, large)
y genera una figura panorámica de alta calidad que incluye:
  - Panel A: Matriz Heatmap (Benchmark x Tamaño de problema) con celdas coloreadas, valores
             porcentuales, promedio global y delta de escalabilidad (large - tiny).
  - Panel B: Evolución de la ocupación según el tamaño del problema (curvas de escalabilidad
             y dispersión por tamaño, distinguiendo patrones saturados, escalables y limitados).

Uso:
    python3 analisis/grafica_ocupacion_vl.py [opciones]

Opciones:
    -i, --input-dir <dir>   Directorio base de resultados (por defecto: busca ./resultados o ../resultados).
    -o, --output <archivo>  Ruta de la figura generada (por defecto: analisis/output/globales/grafica_ocupacion_vl.png).
    --csv <archivo>         Ruta para exportar datos completos a CSV (por defecto: analisis/output/globales/ocupacion_vl.csv).
    --dpi <int>             Resolución DPI de la imagen (por defecto: 300).
"""

from __future__ import annotations

import argparse
import csv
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
COLORES_TAMANOS = {
    "tiny": "#5B8FF9",
    "small": "#5AD8A6",
    "medium": "#F6BD16",
    "large": "#E86452",
}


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


def extraer_datos_ocupacion(json_path: Path) -> dict[str, float | int | str]:
    """Extrae métricas de ocupación, VL y políticas de cola de un JSON."""
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"[AVISO] No se pudo leer '{json_path}': {e}", file=sys.stderr)
        return {
            "schema_version": "",
            "occupancy": 0.0,
            "vl_elems": 0.0,
            "vl_bits": 0.0,
            "avl_bits": 0.0,
            "rvl_bits": 0.0,
            "vlmax_elems": 0.0,
            "lmul": 1.0,
            "ta_count": 0,
            "tu_count": 0,
            "total_vec": 0,
        }

    schema_version = str(data.get("schema_version", ""))

    regions = data.get("regions", [])
    if not regions:
        return {
            "schema_version": schema_version,
            "occupancy": 0.0,
            "vl_elems": 0.0,
            "vl_bits": 0.0,
            "avl_bits": 0.0,
            "rvl_bits": 0.0,
            "vlmax_elems": 0.0,
            "lmul": 1.0,
            "ta_count": 0,
            "tu_count": 0,
            "total_vec": 0,
        }

    region = next((r for r in regions if r.get("name") == "GLOBAL_REGION"), regions[0])
    counters = region.get("counters", {})
    gs = counters.get("global_stats", {})

    occ = float(gs.get("avg_occupancy", 0.0))
    vl_elems = float(gs.get("avg_vl_elems", 0.0))
    vl_bits = float(gs.get("avg_vl_bits", 0.0))
    # En schema 2.0.0 las métricas de AVL y RVL se registran en bytes (avg_avl_bytes, avg_rvl_bytes)
    avl_bytes = float(gs.get("avg_avl_bytes", 0.0))
    rvl_bytes = float(gs.get("avg_rvl_bytes", 0.0))
    vlmax_elems = float(gs.get("avg_vlmax_elems", 0.0))
    lmul = float(gs.get("avg_lmul", 1.0))
    ta_count = int(gs.get("ta_effective", 0))
    tu_count = int(gs.get("tu_effective", 0))

    sew_list = counters.get("instructions_previous_version", {}).get("sew", [])
    total_vec = sum(s.get("instr", 0) for s in sew_list)

    return {
        "schema_version": schema_version,
        "occupancy": occ,
        "vl_elems": vl_elems,
        "vl_bits": vl_bits,
        "avl_bytes": avl_bytes,
        "rvl_bytes": rvl_bytes,
        "vlmax_elems": vlmax_elems,
        "lmul": lmul,
        "ta_count": ta_count,
        "tu_count": tu_count,
        "total_vec": total_vec,
    }


def cargar_datos(dir_resultados: Path) -> dict[str, dict[str, dict[str, float | int]]]:
    """Carga y organiza los resultados por benchmark y escala de problema."""
    patron = dir_resultados / "*" / "*.json"
    archivos = sorted(glob.glob(str(patron)))
    if not archivos:
        sys.exit(f"Error: No se encontraron archivos JSON en '{patron}'.")

    datos: dict[str, dict[str, dict[str, float | int]]] = {}

    for archivo in archivos:
        p = Path(archivo)
        size = p.parent.name
        bench = p.stem

        if size not in TAMANOS_ORDEN:
            continue

        res = extraer_datos_ocupacion(p)
        if bench not in datos:
            datos[bench] = {}
        datos[bench][size] = res

    return datos


def generar_figura_ocupacion(
    datos: dict[str, dict[str, dict[str, float | int]]],
    ruta_salida: Path,
    dpi: int = 300,
) -> None:
    """Genera la figura de 2 paneles (Matriz Heatmap y Curvas de Evolución)."""
    benchmarks = sorted(datos.keys())
    if not benchmarks:
        print("[AVISO] No hay datos disponibles para graficar.")
        return

    # Calcular ocupación media global y ordenación de benchmarks
    medias_bench = {}
    deltas_bench = {}
    for b in benchmarks:
        occs = [datos[b].get(s, {}).get("occupancy", 0.0) * 100.0 for s in TAMANOS_ORDEN]
        medias_bench[b] = np.mean(occs) if occs else 0.0
        occ_tiny = datos[b].get("tiny", {}).get("occupancy", 0.0) * 100.0
        occ_large = datos[b].get("large", {}).get("occupancy", 0.0) * 100.0
        deltas_bench[b] = occ_large - occ_tiny

    # Ordenar benchmarks de mayor a menor ocupación media
    benchmarks_ordenados = sorted(benchmarks, key=lambda b: medias_bench[b], reverse=True)

    # Configuración de estilo
    plt.rcParams.update({
        "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
        "axes.edgecolor": "#334155",
        "axes.linewidth": 0.9,
    })

    fig, (ax_heat, ax_evol) = plt.subplots(
        1, 2, figsize=(15.5, 7.2), gridspec_kw={"width_ratios": [1.15, 1.0]}
    )
    fig.suptitle(
        "Capítulo 3: Ocupación Vectorial Normalizada (ρ = VL / VLMAX) en el Corpus RiVEC\n"
        r"Efecto de la escala del problema (tiny → large) y caracterización de subutilización de lanes",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    # --- PANEL A: MATRIZ HEATMAP ---
    # Matriz con filas: benchmarks + FILA PROMEDIO
    # Columnas: tiny, small, medium, large, PROMEDIO, DELTA
    n_bench = len(benchmarks_ordenados)
    matriz_vals = np.zeros((n_bench + 1, len(TAMANOS_ORDEN)))

    for i, b in enumerate(benchmarks_ordenados):
        for j, s in enumerate(TAMANOS_ORDEN):
            matriz_vals[i, j] = datos[b].get(s, {}).get("occupancy", 0.0) * 100.0

    # Fila de promedio por tamaño
    for j in range(len(TAMANOS_ORDEN)):
        matriz_vals[-1, j] = np.mean(matriz_vals[:-1, j])

    # Colormap personalizado: rojo coral suave (<30%) -> ámbar/amarillo (30-70%) -> azul/turquesa (>70%)
    colores_mapa = ["#fca5a5", "#fde047", "#86efac", "#38bdf8"]
    cmap_custom = LinearSegmentedColormap.from_list("OcupacionGrad", colores_mapa, N=256)

    im = ax_heat.imshow(matriz_vals, cmap=cmap_custom, vmin=0, vmax=100, aspect="auto")

    # Etiquetas de ejes del Heatmap
    ax_heat.set_xticks(range(len(TAMANOS_ORDEN)))
    ax_heat.set_xticklabels([s.capitalize() for s in TAMANOS_ORDEN], fontsize=11, fontweight="bold")
    ax_heat.set_yticks(range(n_bench + 1))
    nombres_y = benchmarks_ordenados + ["PROMEDIO GLOBAL"]
    ax_heat.set_yticklabels(nombres_y, fontsize=10, fontweight="bold")

    # Resaltar la fila de promedio
    ax_heat.axhline(n_bench - 0.5, color="#1e293b", linewidth=1.8, linestyle="-")

    # Anotar valores en cada celda
    for i in range(n_bench + 1):
        for j in range(len(TAMANOS_ORDEN)):
            val = matriz_vals[i, j]
            color_txt = "#0f172a" if val < 85 else "#092e40"
            peso = "bold" if i == n_bench else "normal"
            ax_heat.text(
                j, i, f"{val:.1f}%", ha="center", va="center", color=color_txt, fontsize=9.2, fontweight=peso
            )

    ax_heat.set_title("Panel A: Matriz de Ocupación ρ (%) por Escala", fontsize=11.5, fontweight="bold", pad=10)
    cbar = fig.colorbar(im, ax=ax_heat, fraction=0.046, pad=0.04)
    cbar.set_label("Ocupación Normalizada ρ (%)", fontsize=10, fontweight="bold")
    cbar.ax.yaxis.set_major_formatter(ticker.PercentFormatter(xmax=100, decimals=0))

    # --- PANEL B: EVOLUCIÓN ENTRE TAMAÑOS Y PATRONES DE ESCALABILIDAD ---
    # Clasificar en 3 grupos de comportamiento arquitectural:
    # 1. Totalmente Saturados (ρ ~ 100%)
    # 2. Fuertemente Escalables (salto notable de tiny a large)
    # 3. Limitados / Bound (ocupación baja independiente del tamaño)

    colores_patrones = {
        "saturado": "#059669",      # Verde esmeralda
        "escalable": "#2563eb",     # Azul fuerte
        "limitado": "#dc2626",      # Rojo
    }

    x_indices = np.arange(len(TAMANOS_ORDEN))

    for b in benchmarks:
        occs = [datos[b].get(s, {}).get("occupancy", 0.0) * 100.0 for s in TAMANOS_ORDEN]
        delta = deltas_bench[b]
        media = medias_bench[b]

        # Clasificación
        if media >= 95.0 and delta < 15.0:
            estilo = {"color": colores_patrones["saturado"], "alpha": 0.75, "lw": 1.8, "ls": "-"}
            marker = "o"
        elif delta >= 25.0:
            estilo = {"color": colores_patrones["escalable"], "alpha": 0.90, "lw": 2.2, "ls": "-"}
            marker = "s"
        else:
            estilo = {"color": colores_patrones["limitado"], "alpha": 0.80, "lw": 1.8, "ls": "--"}
            marker = "^"

        line = ax_evol.plot(
            x_indices, occs, marker=marker, markersize=5.5, **estilo
        )[0]

        # Etiqueta al final de la línea para benchmarks clave
        if b in ("axpy", "swaptions", "blackscholes", "particlefilter", "pathfinder", "jacobi-2d", "spmv", "canneal", "lavaMD"):
            pos_y = occs[-1]
            ax_evol.annotate(
                f" {b}",
                xy=(3, pos_y),
                xytext=(2, 0),
                textcoords="offset points",
                va="center",
                fontsize=8,
                fontweight="bold",
                color=line.get_color(),
            )

    # Curva media global
    medias_tam = [matriz_vals[-1, j] for j in range(len(TAMANOS_ORDEN))]
    ax_evol.plot(
        x_indices,
        medias_tam,
        color="#0f172a",
        linewidth=3.2,
        marker="D",
        markersize=7,
        label="Media Global RiVEC",
        zorder=10,
    )

    ax_evol.set_xticks(x_indices)
    ax_evol.set_xticklabels([s.capitalize() for s in TAMANOS_ORDEN], fontsize=11, fontweight="bold")
    ax_evol.set_ylabel("Ocupación Normalizada ρ = VL / VLMAX (%)", fontsize=11, fontweight="bold", labelpad=8)
    ax_evol.set_xlabel("Escala del Problema", fontsize=11, fontweight="bold", labelpad=8)
    ax_evol.set_ylim(-2, 105)
    ax_evol.yaxis.set_major_formatter(ticker.PercentFormatter(xmax=100, decimals=0))
    ax_evol.grid(True, linestyle="--", alpha=0.5, zorder=0)

    # Leyenda explicativa de categorías
    elementos_leyenda = [
        plt.Line2D([0], [0], color=colores_patrones["saturado"], lw=2, marker="o", label="Saturados (ρ ≈ 100%)"),
        plt.Line2D([0], [0], color=colores_patrones["escalable"], lw=2, marker="s", label="Escalables (Δ > +25%)"),
        plt.Line2D([0], [0], color=colores_patrones["limitado"], lw=2, ls="--", marker="^", label="Limitados (ρ < 55%)"),
        plt.Line2D([0], [0], color="#0f172a", lw=3, marker="D", label="Media Global RiVEC"),
    ]
    ax_evol.legend(handles=elementos_leyenda, loc="upper left", fontsize=9, framealpha=0.92)
    ax_evol.set_title("Panel B: Curvas de Escalabilidad Inter-Tamaño", fontsize=11.5, fontweight="bold", pad=10)

    # Ajuste de bordes
    plt.tight_layout(rect=[0, 0.03, 1, 0.95])

    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(ruta_salida, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] Gráfica de ocupación guardada en: {ruta_salida}")


def generar_figura_barras_bytes(
    datos: dict[str, dict[str, dict[str, float | int | str]]],
    ruta_salida: Path,
    campo: str = "avl_bytes",
    titulo_metrica: str = "AVL",
    nombre_campo_json: str = "avg_avl_bytes",
    dpi: int = 300,
) -> None:
    """Genera un gráfico de barras agrupadas de longitud vectorial (AVL o RVL) en bytes por benchmark y tamaño."""
    benchmarks = sorted(datos.keys())
    if not benchmarks:
        print(f"[AVISO] No hay datos disponibles para graficar barras de {titulo_metrica}.")
        return

    # Comprobación de versión de esquema (requiere 2.0.0 o 2.0.1+)
    archivos_antiguos = []
    total_archivos = 0
    for b in benchmarks:
        for s in TAMANOS_ORDEN:
            d = datos[b].get(s, {})
            if d:
                total_archivos += 1
                v = d.get("schema_version", "")
                if not (v.startswith("2.0.") or v.startswith("2.")):
                    archivos_antiguos.append(f"{b}/{s} (version='{v}')")

    if archivos_antiguos:
        print(
            f"[INFO] Se omite la generación de la gráfica de barras de {titulo_metrica} ({ruta_salida.name}):\n"
            f"       Se requiere schema_version >= '2.0.0' ({nombre_campo_json}), pero {len(archivos_antiguos)}/{total_archivos} "
            f"archivos tienen versión previa o no contienen dicho campo.",
            file=sys.stderr,
        )
        return

    fig, ax = plt.subplots(figsize=(16.0, 7.5))

    n_bench = len(benchmarks)
    x = np.arange(n_bench)
    tamanios = TAMANOS_ORDEN
    n_tam = len(tamanios)
    width = 0.19  # Ancho de cada barra

    # Hallar valor máximo de bytes para dimensionar el eje Y
    max_bytes = 0.0
    for b in benchmarks:
        for s in tamanios:
            vb = float(datos[b].get(s, {}).get(campo, 0.0))
            if vb > max_bytes:
                max_bytes = vb

    # Eje Y: Escala logarítmica (base 2) con inicio en (16384 bits / 8) / 4 = 2048 B / 4 = 512 B
    vlen_bytes = 16384.0 / 8.0  # 2048 Bytes
    ymin = vlen_bytes / 4.0      # 512 Bytes
    top_calc = max(vlen_bytes, max_bytes)
    ymax = 2.0 ** np.ceil(np.log2(top_calc * 1.8))

    # Barras para cada tamaño
    for i, s in enumerate(tamanios):
        vals = [float(datos[b].get(s, {}).get(campo, 0.0)) for b in benchmarks]
        offsets = x + (i - (n_tam - 1) / 2.0) * width
        vals_plot = [max(v, ymin) if v > 0 else ymin for v in vals]
        rects = ax.bar(
            offsets,
            vals_plot,
            width,
            label=f"Escala {s.capitalize()}",
            color=COLORES_TAMANOS[s],
            edgecolor="#1e293b",
            linewidth=0.7,
            zorder=3,
        )

        # Anotar el valor exacto encima de cada barra
        for rect, real_v in zip(rects, vals):
            if real_v > 0:
                color_txt = "#64748b" if real_v < ymin else "#0f172a"
                txt = f"{int(round(real_v))}" if real_v >= ymin else f"({int(round(real_v))})"
                ax.annotate(
                    txt,
                    xy=(rect.get_x() + rect.get_width() / 2.0, rect.get_height()),
                    xytext=(0, 4),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    fontweight="bold",
                    color=color_txt,
                    rotation=90,
                    zorder=4,
                )

    # Línea de referencia VLEN = 2048 Bytes (16384 bits)
    ax.axhline(
        vlen_bytes,
        color="#dc2626",
        linestyle="--",
        linewidth=1.3,
        alpha=0.85,
        label=f"VLEN = 2k ({int(vlen_bytes)} Bytes)",
        zorder=2,
    )

    # Eje X: Benchmarks
    ax.set_xticks(x)
    ax.set_xticklabels(benchmarks, fontsize=10.5, fontweight="bold", rotation=20, ha="right")
    ax.set_xlabel("Benchmark", fontsize=11.5, fontweight="bold", labelpad=8)

    # Configuración de escala logarítmica y ticks
    ax.set_yscale("log", base=2)
    ax.set_ylim(ymin, ymax)

    ticks_y = [ymin * (2.0 ** k) for k in range(int(np.log2(ymax / ymin)) + 1)]
    labels_y = [f"{int(t)}" if t < 1024 else f"{int(t // 1024)}k" for t in ticks_y]
    ax.set_yticks(ticks_y)
    ax.set_yticklabels(labels_y, fontsize=10.5, fontweight="bold")
    ax.set_ylabel(f"Bytes ({titulo_metrica}) — Escala Logarítmica (base 2)", fontsize=11.5, fontweight="bold", labelpad=8)

    ax.grid(axis="y", which="both", linestyle="--", alpha=0.5, zorder=0)

    ax.set_title(
        f"Longitud Vectorial ({titulo_metrica}) Media en Bytes ({nombre_campo_json}) por Benchmark y Escala de Problema",
        fontsize=13,
        fontweight="bold",
        pad=30,
    )

    ax.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=5,
        fontsize=9.5,
        framealpha=0.95,
        edgecolor="#cbd5e1",
    )

    plt.tight_layout()
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(ruta_salida, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] Gráfica de barras de {titulo_metrica} guardada en: {ruta_salida}")


def exportar_csv(
    datos: dict[str, dict[str, dict[str, float | int]]],
    ruta_csv: Path,
) -> None:
    """Exporta todas las métricas de ocupación y colas a CSV."""
    ruta_csv.parent.mkdir(parents=True, exist_ok=True)
    cabeceras = ["benchmark"]
    for s in TAMANOS_ORDEN:
        cabeceras.extend([
            f"occupancy_{s}_pct",
            f"avg_vl_{s}",
            f"avg_vlmax_{s}",
            f"avg_lmul_{s}",
            f"ta_tail_instr_{s}",
            f"total_vec_{s}",
        ])
    cabeceras.extend(["mean_occupancy_pct", "delta_large_minus_tiny_pct"])

    with open(ruta_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(cabeceras)

        for b in sorted(datos.keys()):
            row: list[object] = [b]
            occs = []
            for s in TAMANOS_ORDEN:
                d = datos[b].get(s, {})
                occ_pct = d.get("occupancy", 0.0) * 100.0
                occs.append(occ_pct)
                row.extend([
                    f"{occ_pct:.2f}",
                    f"{d.get('vl_elems', 0.0):.2f}",
                    f"{d.get('vlmax_elems', 0.0):.2f}",
                    f"{d.get('lmul', 1.0):.2f}",
                    d.get("ta_count", 0),
                    d.get("total_vec", 0),
                ])
            mean_occ = np.mean(occs) if occs else 0.0
            delta = occs[-1] - occs[0] if len(occs) == 4 else 0.0
            row.extend([f"{mean_occ:.2f}", f"{delta:.2f}"])
            writer.writerow(row)

        # Fila de promedio global
        row_avg: list[object] = ["PROMEDIO_GLOBAL"]
        prom_occs = []
        for s in TAMANOS_ORDEN:
            s_occs = [datos[b].get(s, {}).get("occupancy", 0.0) * 100.0 for b in datos]
            s_vls = [datos[b].get(s, {}).get("vl_elems", 0.0) for b in datos]
            s_vlmaxs = [datos[b].get(s, {}).get("vlmax_elems", 0.0) for b in datos]
            s_lmuls = [datos[b].get(s, {}).get("lmul", 1.0) for b in datos]
            s_tas = [datos[b].get(s, {}).get("ta_count", 0) for b in datos]
            s_vecs = [datos[b].get(s, {}).get("total_vec", 0) for b in datos]

            p_occ = np.mean(s_occs) if s_occs else 0.0
            prom_occs.append(p_occ)
            row_avg.extend([
                f"{p_occ:.2f}",
                f"{np.mean(s_vls):.2f}",
                f"{np.mean(s_vlmaxs):.2f}",
                f"{np.mean(s_lmuls):.2f}",
                int(np.sum(s_tas)),
                int(np.sum(s_vecs)),
            ])
        row_avg.extend([f"{np.mean(prom_occs):.2f}", f"{prom_occs[-1] - prom_occs[0]:.2f}"])
        writer.writerow(row_avg)

    print(f"[OK] CSV de ocupación guardado en: {ruta_csv}")


def imprimir_tabla_consola(datos: dict[str, dict[str, dict[str, float | int]]]) -> None:
    """Muestra un resumen ordenado en la terminal."""
    print("\n" + "=" * 86)
    print("CAPÍTULO 3: OCUPACIÓN VECTORIAL NORMALIZADA (ρ = VL/VLMAX) EN RiVEC")
    print("=" * 86)
    print(f"{'Benchmark':<16} | {'Tiny':>8} | {'Small':>8} | {'Medium':>8} | {'Large':>8} | {'Media':>8} | {'Delta':>8}")
    print("-" * 86)

    benchmarks = sorted(datos.keys())
    medias = {b: np.mean([datos[b].get(s, {}).get("occupancy", 0.0) * 100.0 for s in TAMANOS_ORDEN]) for b in benchmarks}
    benchmarks_ord = sorted(benchmarks, key=lambda b: medias[b], reverse=True)

    for b in benchmarks_ord:
        occs = [datos[b].get(s, {}).get("occupancy", 0.0) * 100.0 for s in TAMANOS_ORDEN]
        delta = occs[-1] - occs[0]
        print(f"{b:<16} | {occs[0]:7.2f}% | {occs[1]:7.2f}% | {occs[2]:7.2f}% | {occs[3]:7.2f}% | {medias[b]:7.2f}% | {delta:+7.2f}%")

    print("-" * 86)
    prom_t = [np.mean([datos[b].get(s, {}).get("occupancy", 0.0) * 100.0 for b in benchmarks]) for s in TAMANOS_ORDEN]
    prom_delta = prom_t[-1] - prom_t[0]
    prom_media = np.mean(prom_t)
    print(f"{'PROMEDIO GLOBAL':<16} | {prom_t[0]:7.2f}% | {prom_t[1]:7.2f}% | {prom_t[2]:7.2f}% | {prom_t[3]:7.2f}% | {prom_media:7.2f}% | {prom_delta:+7.2f}%")
    print("=" * 86 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generador de análisis global de ocupación vectorial (Capítulo 3) a partir de resultados/*/*.json"
    )
    parser.add_argument(
        "-i", "--input-dir",
        default=None,
        help="Directorio base de resultados (por defecto: ./resultados o ../resultados)",
    )
    parser.add_argument(
        "-o", "--output",
        default=str(BASE_DIR / "output" / "globales" / "grafica_ocupacion_vl.png"),
        help="Ruta del archivo de imagen de salida (.png)",
    )
    parser.add_argument(
        "--output-bars",
        default=str(BASE_DIR / "output" / "globales" / "grafica_avl_bytes_barras.png"),
        help="Ruta de la figura de barras de bytes AVL (.png) (por defecto: output/globales/grafica_avl_bytes_barras.png)",
    )
    parser.add_argument(
        "--output-bars-rvl",
        default=str(BASE_DIR / "output" / "globales" / "grafica_rvl_bytes_barras.png"),
        help="Ruta de la figura de barras de bytes RVL (.png) (por defecto: output/globales/grafica_rvl_bytes_barras.png)",
    )
    parser.add_argument(
        "--csv",
        default=str(BASE_DIR / "output" / "globales" / "ocupacion_vl.csv"),
        help="Ruta para exportar el archivo CSV de datos",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Resolución DPI de la figura (por defecto: 300)",
    )

    args = parser.parse_args()

    dir_resultados = buscar_directorio_resultados(args.input_dir)
    print(f"Leyendo archivos JSON desde: {dir_resultados}/*/*.json")

    datos = cargar_datos(dir_resultados)
    imprimir_tabla_consola(datos)

    ruta_salida = Path(args.output).resolve()
    generar_figura_ocupacion(datos, ruta_salida, dpi=args.dpi)

    ruta_salida_barras = Path(args.output_bars).resolve()
    generar_figura_barras_bytes(
        datos,
        ruta_salida_barras,
        campo="avl_bytes",
        titulo_metrica="AVL",
        nombre_campo_json="avg_avl_bytes",
        dpi=args.dpi,
    )

    ruta_salida_barras_rvl = Path(args.output_bars_rvl).resolve()
    generar_figura_barras_bytes(
        datos,
        ruta_salida_barras_rvl,
        campo="rvl_bytes",
        titulo_metrica="RVL",
        nombre_campo_json="avg_rvl_bytes",
        dpi=args.dpi,
    )

    if args.csv:
        ruta_csv = Path(args.csv).resolve()
        exportar_csv(datos, ruta_csv)


if __name__ == "__main__":
    main()
