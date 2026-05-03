# run_pipeline.py
from __future__ import annotations
import sys
import subprocess
from pathlib import Path


def main():
    # 1) Prüfung der Eingabeparameter
    if len(sys.argv) < 2:
        print("Usage: python run_pipeline.py <input_yaml>")
        sys.exit(1)

    yaml_path = Path(sys.argv[1])
    if not yaml_path.exists():
        sys.exit(f"[run_pipeline] Eingabedatei nicht gefunden: {yaml_path}")

    stem = yaml_path.stem
    mapped_path = Path(f"mapped_{stem}.json")
    refined_path = Path(f"refined_{stem}.json")

    print(f"[run_pipeline] Starte Pipeline für: {yaml_path}")
    print(f"[run_pipeline] Mapping-Output wird:   {mapped_path}")
    print(f"[run_pipeline] Refine-Output wird:    {refined_path}")
    print("-" * 60)

    # 2) Schritt 1: mapping.py aufrufen
    print("[run_pipeline] Schritt 1: mapping.py ...")
    result = subprocess.run(
        [sys.executable, "mapping.py", str(yaml_path)],
        cwd=Path(__file__).parent,
    )
    if result.returncode != 0:
        sys.exit(f"[run_pipeline] mapping.py failed with exit code {result.returncode}")

    # 3) prüfen, ob mapping-Ausgabe existiert
    if not mapped_path.exists():
        sys.exit(
            f"[run_pipeline] Fehler: {mapped_path} wurde nicht erzeugt.\n"
            "Bitte prüfen, ob mapping.py korrekt den Dateinamen mapped_<stem>.json schreibt."
        )

    # 4) refine.py aufrufen
    print("[run_pipeline] Schritt 2: refine.py ...")
    result = subprocess.run(
        [sys.executable, "refine.py", str(mapped_path), str(refined_path)],
        cwd=Path(__file__).parent,
    )
    if result.returncode != 0:
        sys.exit(f"[run_pipeline] refine.py failed with exit code {result.returncode}")

    print("-" * 60)
    print("✨ Pipeline abgeschlossen!")
    print(f"📄 Mapping-Datei:  {mapped_path}")
    print(f"📄 Refined-Datei:  {refined_path}")


if __name__ == "__main__":
    main()
