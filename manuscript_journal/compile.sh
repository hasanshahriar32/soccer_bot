#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
mkdir -p build submission

echo "========================================================"
echo "   Compiling HazBot Journal Manuscript (IEEEtran)"
echo "========================================================"

if command -v pdflatex >/dev/null 2>&1 && command -v bibtex >/dev/null 2>&1; then
    pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex
    bibtex build/main
    pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex
    pdflatex -interaction=nonstopmode -halt-on-error -output-directory=build main.tex
else
    printf '%s\n' 'Install TeX Live (pdflatex + bibtex) or upload to Overleaf.' >&2
    exit 1
fi

cp build/main.pdf submission/HazBot_Journal_Manuscript.pdf
printf '\n%s\n' '========================================================'
printf '%s\n' ' [SUCCESS] Built submission/HazBot_Journal_Manuscript.pdf'
printf '%s\n' '========================================================'
