# mapping.py
from __future__ import annotations
import yaml, json, sys
from pathlib import Path
from openai import OpenAI

EXTRACT_MODEL = "gpt-4o" 

def extract_assembly_action(description: str) -> str:
    """
    Lässt ein LLM aus einer Beschreibung eine kurze, zusammenfassende Montageaktion extrahieren.
    Die Ausgabesprache entspricht der Eingabesprache.
    Beispiele:
      EN: 'Insert the shafts ...' -> 'Insert planet shafts'
      DE: 'Wellen einsetzen ...' -> 'Wellen einsetzen'
    """
    if not description.strip():
        return "--"

    client = OpenAI()

    prompt = f"""
Analysiere den folgenden Text und erkenne seine Sprache eindeutig
(z.B. Englisch, Deutsch).

Extrahiere daraus genau EINE zusammenfassende Montageaktion,
die den gesamten beschriebenen Schritt auf höherer Ebene beschreibt
und nicht nur einen vorbereitenden Teilschritt (z.B. NICHT nur "Apply grease").

Wenn der Eingabetext Deutsch ist, wähle möglichst eines dieser Verben
oder ein sehr nah verwandtes technisches Verb.
Vermeide allgemeine Verben wie 'installieren', 'montieren',wenn ein spezifischeres
Verb wie 'einsetzen', 'montieren' oder 'aufschieben' passt.

Besondere Regel zur Auswahl der Aktion:
- Wenn im Text sowohl vorbereitende Tätigkeiten vorkommen
  (z.B. reinigen, prüfen, fetten, schmieren, ausrichten)
  als auch eigentliche Fügevorgänge oder Montagehandlungen
  (z.B. einsetzen, montieren, verschrauben, zusammenbauen),
  dann wähle IMMER die Montage-/Fügehandlung als Oberbegriff
  (z.B. "Assemble sun gear", "Install planet shafts").
- Verwende keine rein vorbereitenden Verben wie "apply grease" als einzige Aktion,
  wenn ein klarer Montage-/Füge-Schritt beschrieben ist.

Regeln für die Ausgabe:
- Die Sprache der AUSGABE MUSS exakt dieselbe sein wie die Sprache des Eingabetextes.
- Keine Übersetzung in eine andere Sprache.
- Wenn der Eingabetext Englisch ist → Ausgabe auf Englisch.
- Wenn der Eingabetext Deutsch ist → Ausgabe auf Deutsch.
- Wenn der Eingabetext Spanisch ist → Ausgabe auf Spanisch.
- Gib eine kurze, prägnante Montageaktion als Phrase zurück
  (typischerweise 2–6 Wörter, vorzugsweise Verb + Objekt),
  z.B. "Assemble sun gear module", "Insert planet shafts",
  "Planetenwellen einsetzen".
- Keine Aufzählung mehrerer Aktionen.
- Keine vollständigen Sätze, keine Nebensätze.
- Gib ausschließlich die Aktion zurück, ohne Erklärungen oder Zusatztext.

TEXT:
{description}
"""

    resp = client.chat.completions.create(
        model=EXTRACT_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "Du extrahierst präzise, kurze Montageaktionen in derselben Sprache "
                    "wie der Eingabetext. Gib nur die Aktion zurück, ohne Erklärungen."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0,
    )

    return (resp.choices[0].message.content or "").strip()





ONTOLOGY_PATH = "assembly_to_disassembly.json"  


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
    #   python mapping.py battery_assembly.yaml
    #   python mapping.py traxxas_step_A.yaml
    if len(sys.argv) < 2:
        print("ERROR: Bitte Eingabedatei angeben.\nUsage: python mapping.py <input_yaml>")
        sys.exit(1)
    """
    Hauptfunktion:
      1) Ontologie laden
      2) Assembly-YAML laden
      3) Für jeden Schritt:
           - kanonische Montageaktion bestimmen
           - zugehörige Demontageaktion aus Ontologie lesen
      4) Ergebnisse als JSON-Datei ausgeben
    """
    input_path = sys.argv[1]
    stem = Path(input_path).stem
    output_path = f"mapped_{stem}.json"

    synonym_index, canon_to_disassembly = load_ontology(ONTOLOGY_PATH)

    steps = yaml.safe_load(Path(input_path).read_text(encoding="utf-8"))["steps"]
    out = []

    for step in steps:
        desc = step.get("assembly_description", "")
        raw = step.get("assembly_action", "--")

    # 🔹 步骤一：如果 assembly_action 为空或 "--"，用 LLM 从 description 提取
        if raw in (None, "", "--"):
           raw = extract_assembly_action(desc)

        canon = match_canon(raw, synonym_index)
        dis = canon_to_disassembly.get(canon, "--") if canon != "--" else "--"

        out.append({
           "id": step["id"],
           "assembly_action": raw,
           "assembly_description": desc,
           "disassembly_action": dis,
           # "disassembly_description": "--",
           # "note": step.get("note", "--")
    })


# Ergebnis in JSON-Datei schreiben
    Path(output_path).write_text(
        json.dumps(out, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print("✅ Output saved →", output_path)


if __name__ == "__main__":
    main()
