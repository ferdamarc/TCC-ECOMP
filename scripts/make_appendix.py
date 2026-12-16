"""Apêndices da monografia com o código completo dos dois sistemas -> docs/written/apendices.tex.

O arquivo gerado é incluído no monografia_EC.tex por \\input{apendices}. Rode de novo sempre que o
código mudar.

Exemplo:
    python scripts/make_appendix.py
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "written" / "apendices.tex"

INTRO_ESTIMATION = (
    "Este apêndice reúne o código do sistema de estimativa da lâmina, escrito em Python 3.12, "
    "com exceção da ferramenta de escolha dos pivôs, escrita em JavaScript no editor de código do GEE. "
    "Os módulos ficam no pacote \\texttt{tcc\\_irrigation}, e os programas, na pasta \\texttt{scripts}. "
    "Os arquivos de configuração e de credenciais não são reproduzidos. "
    "O código também está disponível no repositório do trabalho \\cite{marcelino2026tccecomp}."
)
INTRO_GEESEBAL = (
    "Os três arquivos a seguir foram adaptados do geeSEBAL 0.1.1 \\cite{laipelt2021geesebalcode} para "
    "a coleção 2 do Landsat. Os demais arquivos do geeSEBAL são usados sem alteração e estão no "
    "repositório original. O geeSEBAL é distribuído sob a licença MIT, que exige a reprodução do aviso "
    "abaixo junto com o código."
)
INTRO_IOT = (
    "Este apêndice reúne o código do sistema IoT: o programa de envio e o programa de avaliação, "
    "escritos em Python 3.12, com o pacote \\texttt{tcc\\_bench}, e o \\textit{firmware} da placa NodeMCU, "
    "escrito em C++ sobre o \\textit{framework} Arduino, com a extensão PlatformIO. "
    "O arquivo com o nome e a senha da rede Wi-Fi e o endereço do intermediário, \\texttt{secrets.h}, "
    "não é reproduzido."
)

MODULES = ["settings", "gee_auth", "pivots", "extract", "weather", "soil", "kc_ndvi", "phenology",
           "eto", "water_balance", "sebal", "metrics", "pipeline"]
GEESEBAL = "src/tcc_irrigation/geesebal/"

# (título, rótulo, introdução, [(seção, introdução da seção, [arquivos])])
APPENDICES = [
    ("Código do sistema de estimativa da lâmina", "ap:codigo_estimativa", INTRO_ESTIMATION, [
        ("Ferramenta de escolha dos pivôs", "", ["scripts/gee/escolher_area.js"]),
        ("Programas", "", ["scripts/select_pivots.py", "scripts/run_study.py", "scripts/make_figures.py"]),
        ("Módulos", "", [f"src/tcc_irrigation/{m}.py" for m in MODULES]),
        ("Adaptação do geeSEBAL", INTRO_GEESEBAL,
         [GEESEBAL + "LICENSE", GEESEBAL + "image.py", GEESEBAL + "masks.py", GEESEBAL + "meteorology.py"]),
    ]),
    ("Código do sistema IoT", "ap:codigo_iot", INTRO_IOT, [
        ("Programa de envio", "", ["scripts/run_replay.py", "src/tcc_bench/replay.py", "src/tcc_bench/protocol.py"]),
        ("Programa de avaliação", "", ["scripts/evaluate_bench.py", "src/tcc_bench/evaluation.py"]),
        ("\\texorpdfstring{\\textit{Firmware}}{Firmware}", "",
         ["hardware/firmware/platformio.ini", "hardware/firmware/include/config.h",
          "hardware/firmware/src/main.cpp", "hardware/firmware/src/messages.h",
          "hardware/firmware/src/messages.cpp", "hardware/firmware/src/led_bar.h",
          "hardware/firmware/src/flow_source.h"]),
    ]),
]

LANGUAGE = {".py": "Python", ".js": "JavaScript", ".cpp": "C++", ".h": "C++"}

# o listings lê bytes: cada caractere fora do ASCII precisa de um equivalente em LaTeX
LITERATE = {
    "á": r"\'a", "à": r"\`a", "â": r"\^a", "ã": r"\~a", "é": r"\'e", "ê": r"\^e", "í": r"\'\i",
    "ó": r"\'o", "ô": r"\^o", "õ": r"\~o", "ú": r"\'u", "ç": r"\c{c}", "Á": r"\'A", "Ã": r"\~A",
    "Ç": r"\c{C}", "Í": r"\'I", "Ó": r"\'O", "Ú": r"\'U", "–": "--", "—": "---",
    "°": r"$^\circ$", "²": r"$^2$", "³": r"$^3$", "µ": r"$\mu$", "·": r"$\cdot$", "×": r"$\times$",
    "Δ": r"$\Delta$", "Σ": r"$\Sigma$", "θ": r"$\theta$", "ρ": r"$\rho$", "→": r"$\rightarrow$",
    "−": r"$-$", "≥": r"$\geq$",
}

PREAMBLE = r"""%% Gerado por scripts/make_appendix.py a partir do código do repositório. Não editar à mão.
\lstdefinelanguage{JavaScript}{
  keywords={var, let, const, function, return, if, else, for, while, new, true, false, null},
  sensitive=true, comment=[l]{//}, morecomment=[s]{/*}{*/}, morestring=[b]', morestring=[b]"
}
\lstset{
  basicstyle=\ttfamily\scriptsize, keywordstyle=\bfseries, commentstyle=\itshape,
  numbers=left, numberstyle=\tiny, numbersep=6pt, frame=tb, framesep=4pt, xleftmargin=1.5em,
  breaklines=true, postbreak=\mbox{$\hookrightarrow$\space}, columns=fixed, keepspaces=true,
  showstringspaces=false, tabsize=4, extendedchars=true, upquote=true,
  literate=%LITERATE%
}
"""


def tex_path(path: str) -> str:
    return path.replace("_", r"\_")


def listing(path: str) -> str:
    text = (ROOT / path).read_text(encoding="utf-8").rstrip("\n")
    unknown = sorted({c for c in text if ord(c) > 127} - LITERATE.keys())
    if unknown:
        raise ValueError(f"{path}: caracteres sem equivalente em LITERATE: {unknown}")
    if r"\end{lstlisting}" in text:
        raise ValueError(f"{path}: o texto encerraria o ambiente lstlisting")
    options = f"title={{\\texttt{{{tex_path(path)}}}}}"
    lang = LANGUAGE.get(Path(path).suffix)
    if lang:
        options = f"language={lang}, " + options
    return f"\\begin{{lstlisting}}[{options}]\n{text}\n\\end{{lstlisting}}\n"


def main() -> None:
    literate = " ".join(f"{{{c}}}{{{{{t}}}}}1" for c, t in LITERATE.items())
    parts = [PREAMBLE.replace("%LITERATE%", literate)]
    for title, label, intro, sections in APPENDICES:
        parts.append(f"\\chapter{{{title}}}\n\\label{{{label}}}\n\n{intro}\n")
        for section, section_intro, files in sections:
            parts.append(f"\\section{{{section}}}\n")
            if section_intro:
                parts.append(f"{section_intro}\n")
            parts.extend(listing(f) for f in files)
    OUT.write_text("\n".join(parts), encoding="utf-8", newline="\n")
    print(f"apêndices em {OUT}")


if __name__ == "__main__":
    main()
