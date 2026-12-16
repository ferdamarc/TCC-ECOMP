"""Figuras da monografia a partir do cache e dos resultados (sem GEE) -> results/figures/<estudo>/.

  ndvi_<pivô>.png       NDVI observado (válido/descartado), série diária interpolada e estágios
  kc_<pivô>.png         Kc estimado pelo NDVI ao longo do ciclo
  balanco_<pivô>.png    depleção × RAW (painel superior); chuva e irrigação (inferior)
  etc_eta.png           ETc × ETa geeSEBAL nas passagens Landsat, por estágio (reta 1:1)

Exemplo:
    python scripts/make_figures.py --config config/estudos/cristalina_2024.yaml
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
import pandas as pd  # noqa: E402

from tcc_irrigation import extract, pipeline, settings  # noqa: E402

SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]   # ordem fixa
INK, INK_2, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "figure.dpi": 150, "savefig.dpi": 300, "font.size": 9, "axes.edgecolor": GRID,
    "axes.labelcolor": INK_2, "xtick.color": INK_2, "ytick.color": INK_2, "text.color": INK,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
    "legend.frameon": False, "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb",
})


def _dates(ax):
    loc = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(loc))


def _stage_lines(ax, stages):
    names = [("plantio", stages.planting), ("desenv.", stages.dev_start), ("interm.", stages.mid_start),
             ("final", stages.late_start), ("colheita", stages.harvest)]
    prev_day, prev_y = None, 2
    for label, day in names:
        ax.axvline(day, color=INK_2, lw=0.8, ls=":")
        # acima do eixo, para não cobrir os dados; estágio curto sobe uma linha para não sobrepor o anterior
        y = 11 if prev_day is not None and (day - prev_day).days < 25 and prev_y == 2 else 2
        ax.annotate(label, (day, 1), xycoords=("data", "axes fraction"), xytext=(0, y),
                    textcoords="offset points", va="bottom", ha="center", fontsize=7, color=INK_2)
        prev_day, prev_y = day, y


def fig_ndvi(p, cfg, daily, out):
    mvf = cfg["sentinel2"]["min_valid_fraction"]
    obs = p.ndvi_obs
    rec = pipeline.daily_ndvi(p, mvf)
    fig, ax = plt.subplots(figsize=(6.5, 3))
    ok = obs["valid_frac"] >= mvf
    ax.plot(rec.index, rec, color=SERIES[0], label="NDVI diário (interpolação das passagens limpas)")
    ax.scatter(obs.index[ok], obs["ndvi"][ok], s=18, color=SERIES[0], edgecolor="#fcfcfb",
               linewidth=1, zorder=3, label="passagem válida")
    ax.scatter(obs.index[~ok], obs["ndvi"][~ok], s=18, marker="x", color=INK_2, zorder=3,
               label=f"descartada (fração válida < {mvf:.2f})")
    _stage_lines(ax, daily.attrs["stages"])
    _dates(ax)
    ax.set_ylabel("NDVI")
    ax.set_title(f"Pivô {p.pivot_id}", loc="left", fontsize=10, pad=22)
    ax.legend(loc="lower center", fontsize=7, ncol=3, bbox_to_anchor=(0.5, -0.32))
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def fig_kc(pid, daily, out):
    fig, ax = plt.subplots(figsize=(6.5, 3))
    ax.plot(daily.index, daily["kc"], color=SERIES[0], label="Kc estimado pelo NDVI")
    _stage_lines(ax, daily.attrs["stages"])
    _dates(ax)
    ax.set_ylabel("Kc")
    ax.set_title(f"Pivô {pid}", loc="left", fontsize=10, pad=22)
    ax.legend(loc="lower center", fontsize=7, bbox_to_anchor=(0.5, -0.32))
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def fig_balance(pid, daily, out):
    fig, (top, bot) = plt.subplots(2, 1, figsize=(6.5, 4.5), sharex=True,
                                   gridspec_kw={"height_ratios": [2, 1]})
    top.plot(daily.index, daily["depletion"], color=SERIES[0], label="depleção D")
    top.plot(daily.index, daily["raw"], color=SERIES[1], lw=1.5, ls="--", label="RAW = p·TAW")
    top.plot(daily.index, daily["taw"], color=INK_2, lw=1, label="TAW")
    top.set_ylabel("mm")
    top.invert_yaxis()   # depleção cresce para baixo: solo seca
    top.legend(loc="lower right", bbox_to_anchor=(1, 1), fontsize=7, ncol=3)
    top.set_title(f"Pivô {pid}", loc="left", fontsize=10)
    bot.bar(daily.index, daily["irr_net"], width=1.0, color=SERIES[0], label="lâmina líquida de irrigação")
    bot.bar(daily.index, daily["p_ef"], width=1.0, color=SERIES[2], label="chuva considerada no balanço")
    bot.set_ylabel("mm")
    bot.legend(loc="lower right", bbox_to_anchor=(1, 1), fontsize=7, ncol=2)
    _dates(bot)
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


# estágio -> (cor, marcador); a forma do marcador distingue os estágios também sem cor
STAGE_STYLE = {"inicial": (SERIES[1], "o"), "desenvolvimento": (SERIES[2], "s"),
               "intermediário": (SERIES[0], "^"), "final": (INK_2, "D")}


def _stage_of(day, st):
    if day < st.dev_start:
        return "inicial"
    if day < st.mid_start:
        return "desenvolvimento"
    if day < st.late_start:
        return "intermediário"
    return "final"


def fig_etc_eta(pairs, dailies, out):
    stage = pd.Series([_stage_of(d, dailies[str(pid)].attrs["stages"])
                       for d, pid in zip(pairs.index, pairs["pivot_id"])], index=pairs.index)
    fig, ax = plt.subplots(figsize=(2.8, 3.3))
    hi = float(pairs[["eta_geesebal", "etc"]].max().max()) * 1.05
    ax.plot([0, hi], [0, hi], color=INK_2, lw=1, ls="--")
    # rótulo abaixo da reta, perto da origem, onde quase não há pares
    ax.annotate("1:1 (ETc = ETa)", (0.08 * hi, 0.08 * hi), xytext=(2, -2), textcoords="offset points",
                rotation=45, rotation_mode="anchor", ha="left", va="top", fontsize=7, color=INK_2)
    handles = []
    for name, (color, marker) in STAGE_STYLE.items():
        sel = stage == name
        ax.scatter(pairs["eta_geesebal"][sel], pairs["etc"][sel], s=24, color=color, marker=marker,
                   edgecolor="#fcfcfb", linewidth=0.8, zorder=3)
        # legenda igual nos três pivôs, mesmo sem passagem em algum estágio
        handles.append(Line2D([], [], ls="", marker=marker, markersize=5, color=color, label=name))
    ax.set_xlim(0, hi)
    ax.set_ylim(0, hi)
    ax.set_aspect("equal")
    ax.set_xlabel("ETa geeSEBAL (mm/dia)")
    ax.set_ylabel("ETc estimada (mm/dia)")
    ax.legend(handles=handles, fontsize=7, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.2),
              title="estágio na passagem do Landsat", title_fontsize=7, columnspacing=1, handletextpad=0.3)
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    args = p.parse_args()
    cfg = settings.load_config(args.config)
    out = ROOT / "results" / "figures" / cfg["study"]["name"]
    out.mkdir(parents=True, exist_ok=True)

    ids = [str(i) for i in cfg["pivots"]["ids"]] or None
    study = pipeline.load_study(extract.cache_dir(cfg), ids)
    _, dailies, pairs = pipeline.run_all(study, cfg)
    for pid, daily in dailies.items():
        fig_ndvi(study[pid], cfg, daily, out / f"ndvi_{pid}.png")
        fig_kc(pid, daily, out / f"kc_{pid}.png")
        fig_balance(pid, daily, out / f"balanco_{pid}.png")
    if not pairs.empty:
        fig_etc_eta(pairs, dailies, out / "etc_eta.png")
    print(f"figuras em {out}")


if __name__ == "__main__":
    main()
