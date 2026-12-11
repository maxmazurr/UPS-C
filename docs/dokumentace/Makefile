# Build KIV/UPS LaTeX documentation (Dokumentace.pdf) with pdflatex.
#   make        compile Dokumentace.tex into Dokumentace.pdf (two passes for TOC/refs)
#   make clean  remove LaTeX auxiliary files (keeps Dokumentace.pdf)
#   make distclean remove auxiliary files and Dokumentace.pdf

TEX := Dokumentace.tex
PDF := Dokumentace.pdf
PDFLATEX := pdflatex -interaction=nonstopmode -halt-on-error

.PHONY: all clean distclean

all: $(PDF)

$(PDF): $(TEX) fig_architecture.png fig_game_fsm.png fig_session_fsm.png fig_sequence.png
	$(PDFLATEX) $(TEX)
	$(PDFLATEX) $(TEX)

clean:
	rm -f *.aux *.log *.out *.toc *.lof *.lot *.fls *.fdb_latexmk

distclean: clean
	rm -f $(PDF)
