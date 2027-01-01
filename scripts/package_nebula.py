"""Package the Nebula Beamer deck without duplicating the project captures."""
from pathlib import Path
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "presentation_nebula.tex"
BUILD = ROOT / "artifacts" / "presentation_build" / "Nebula_Presentation"
ARCHIVE = BUILD.parent / "Nebula_Presentation_Overleaf.zip"


def package() -> None:
    source = SRC.read_text(encoding="utf-8")
    assert source.count(r"\begin{frame}") == 44, "Unexpected slide count"
    assert source.count(r"\note{") == 44, "A slide is missing speaker notes"
    assert not re.search(r"AEGIS|Docker|VMware|SSH", source, re.I)
    # Text-mode citations and speaker notes must escape filename underscores.
    for number, line in enumerate(source.splitlines(), 1):
        if line.startswith((r"\nbsource{", r"\note{")):
            assert not re.search(r"(?<!\\)_", line), f"Unescaped underscore in line {number}"
    frames = re.findall(r"\\begin\{frame\}.*?\\end\{frame\}", source, re.S)
    assert len(frames) == 44
    for i, frame in enumerate(frames[1:-1], 2):
        assert r"\nbbodyrail{" in frame and r"\nbterm{" in frame, f"Missing reading notes on slide {i}"
    referenced = set(re.findall(r"\\nb(?:cropped)?pic\{([^}]+\.png)\}", source)) | {"emsi_logo.png"}
    missing = [f for f in sorted(referenced) if not (ROOT / "captures" / f).is_file()]
    assert not missing, f"Missing capture(s): {missing}"
    # Basic source integrity: matching explicit environments and braces outside comments.
    stripped = re.sub(r"(?<!\\)%[^\n]*", "", source)
    environments = []
    for command, name in re.findall(r"\\(begin|end)\{([^}]+)\}", stripped):
        if command == "begin":
            environments.append(name)
        else:
            assert environments and environments.pop() == name, f"Unmatched environment {name}"
    assert not environments
    depth = 0
    for token in re.finditer(r"(?<!\\)[{}]", stripped):
        depth += 1 if token.group() == "{" else -1
        assert depth >= 0, "Unmatched closing brace"
    assert depth == 0, "Unmatched opening brace"

    BUILD.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SRC, BUILD / SRC.name)
    readme = """NEBULA — Présentation de soutenance (44 diapositives)

Compilation locale : depuis ce dossier, exécuter deux fois :
  pdflatex -interaction=nonstopmode -halt-on-error presentation_nebula.tex

Le fichier PDF s'appellera presentation_nebula.pdf.
Le dossier captures/ d'origine reste à la racine du projet. Le fichier TeX
cherche captures/ à côté de lui ou trois niveaux plus haut.

Sur Overleaf : importer presentation_nebula.tex et le dossier captures/
original. Sélectionner pdfLaTeX et presentation_nebula.tex comme document principal.

Les notes orales sont intégrées avec \\note{...}. Pour les afficher dans un
PDF séparé, remplacer \\setbeameroption{hide notes} par \\setbeameroption{show notes}.
Les fichiers originaux du projet et leurs captures ne sont pas renommés.
"""
    (BUILD / "README.txt").write_text(readme, encoding="utf-8")
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(BUILD / SRC.name, arcname=SRC.name)
        z.write(BUILD / "README.txt", arcname="README.txt")
    with zipfile.ZipFile(ARCHIVE) as z:
        assert z.testzip() is None
        assert all(not n.startswith("captures/") for n in z.namelist())
    print(f"44 diapositives, 44 notes orales, {len(referenced)} figures vérifiées.")
    print(f"Sources : {BUILD}")
    print(f"Archive sans duplication des captures : {ARCHIVE}")


if __name__ == "__main__":
    package()
