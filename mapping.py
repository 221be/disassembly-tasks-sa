# mapping.py
from __future__ import annotations
import yaml, json
from pathlib import Path

ONTOLOGY_PATH = "assembly_to_disassembly.json"  
INPUT_PATH = "battery_assembly.yaml"
OUTPUT_PATH = "mapped.json"

def load_ontology(path: str):
    """
    Lädt die Ontologie-Datei und erstellt zwei Datenstrukturen:

    1) synonym_index:
       { synonyme_unterer_Fall : kanonische_Aktionsbezeichnung }

    2) canon_to_disassembly:
       { kanonische_Aktionsbezeichnung : zugeordnete_Demontageaktion }
    """  
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    canon_to_disassembly = {}
    synonym_index = {}

    for canon, meta in data.items():
        if not isinstance(meta, dict):
            continue

        dis = meta.get("disassembly")
        syns = meta.get("syn", [])
# Kleinschreibung
        canon_lower = canon.lower()
        canon_to_disassembly[canon_lower] = dis
        synonym_index[canon_lower] = canon_lower

        for s in syns:
            synonym_index[s.lower()] = canon_lower

    return synonym_index, canon_to_disassembly


def match_canon(raw_text: str, synonym_index: dict):
    """
    Versucht, in einem gegebenen Aktionstext (raw_text)
    ein bekanntes Synonym zu finden.

    Falls gefunden → gibt die kanonische Aktionsbezeichnung zurück.
    Sonst → "--" (kein Mapping möglich).
    """
    text = raw_text.lower()
    for syn, canon in synonym_index.items():
        if syn in text:
            return canon
    return "--"


def main():
    """
    Hauptfunktion:
      1) Ontologie laden
      2) Assembly-YAML laden
      3) Für jeden Schritt:
           - kanonische Montageaktion bestimmen
           - zugehörige Demontageaktion aus Ontologie lesen
      4) Ergebnisse als JSON-Datei ausgeben
    """
    synonym_index, canon_to_disassembly = load_ontology(ONTOLOGY_PATH)

    steps = yaml.safe_load(Path(INPUT_PATH).read_text(encoding="utf-8"))["steps"]
    out = []

    for step in steps:
        raw = step["action"]
        canon = match_canon(raw, synonym_index)
        dis = canon_to_disassembly.get(canon, "--") if canon != "--" else "--"

        out.append({
            "id": step["id"],
            "assembly_action": raw,     
            "disassembly_action": dis   
        })
 # Ergebnis in JSON-Datei schreiben
    Path(OUTPUT_PATH).write_text(json.dumps(out, ensure_ascii=False, indent=2), "utf-8")
    print("✅ →", OUTPUT_PATH)


if __name__ == "__main__":
    main()

