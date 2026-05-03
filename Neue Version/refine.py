# refine.py — Chat Completions API (messages-Modus)
from __future__ import annotations
import json, os, re, sys
from pathlib import Path
from openai import OpenAI


if len(sys.argv) != 3:
    sys.exit(
        "Usage:\n"
        "  python refine.py <mapped_input.json> <refined_output.json>\n"
    )

IN_PATH = sys.argv[1]
OUT_PATH = sys.argv[2]
MODEL = "gpt-4o"


PROMPT_SYS = """Du verfeinerst Demontageinformationen für allgemeine Montageprozesse.

Für JEDEN Eintrag musst du folgendes Vorgehen strikt einhalten:

1. Erkenne zuerst die Sprache von `assembly_description` (z.B. Deutsch, Englisch, Spanisch, Chinesisch).
2. ALLE Texte, die du erzeugst oder änderst
   (`disassembly_action`, `disassembly_description`, `note`),
   müssen AUSDRÜCKLICH in GENAU DIESER Sprache formuliert sein.
   Die Sprache von `assembly_description` ist die einzige Referenz für die Ausgabesprache.
3. Falls `disassembly_action` == "--", leite aus `assembly_action` und `assembly_description`
   eine passende Demontagehandlung in derselben Sprache ab.
4. Erzeuge eine 1–3 Sätze lange `disassembly_description` in derselben Sprache.
5. Erzeuge eine kurze technische `note` (Werkzeug / Sicherheit / Ablauf) in derselben Sprache.

WICHTIGE Sprachregeln:
- Ignoriere die Sprache dieses Prompts vollständig für deine Ausgabe.
- Verwende KEIN Deutsch, wenn `assembly_description` Englisch ist.
- Verwende KEIN Deutsch, wenn `assembly_description` Spanisch oder in einer anderen Sprache ist.
- Mische NIEMALS Sprachen in einem Eintrag: Ein Eintrag = genau eine Sprache,
  und diese Sprache ist immer die von `assembly_description`.

Gib AUSSCHLIESSLICH JSON mit folgenden Feldern zurück:
- id (string)
- disassembly_action (string)
- disassembly_description (string)
- note (string)

Keine Erklärungen, keinen Fließtext außerhalb des JSON, keinen Markdown, keine Codeblöcke.
"""




PROMPT_USER_TPL = """INPUT ITEMS (JSON):

{items_json}

Aufgabe:
- Ergänze disassembly_action **in der Sprache von assembly_description**.
- Ergänze disassembly_description **in derselben Sprache**.
- Ergänze note **in derselben Sprache**.

Die Ausgabesprache MUSS identisch mit assembly_description sein.
Gib ausschließlich ein JSON-Array zurück.
"""


def load_json(path: str) -> list[dict]:
    """
    Lädt eine JSON-Datei und gibt sie als Python-Liste zurück.
    Beendet das Programm mit Fehlermeldung, falls Datei fehlt oder JSON ungültig ist.
    """
    p = Path(path)
    if not p.exists():
        sys.exit(f"[refine.py] Eingabedatei nicht gefunden: {path}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        sys.exit(f"[refine.py] Fehler beim Lesen von {path}: {e}")


def strip_code_fences(text: str) -> str:
    """
    Entfernt eventuell vorhandene Markdown-Codeblöcke (``` oder ```json),
    sodass reiner JSON-Text übrig bleibt.
    """
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    return t.strip()


def ask_llm_messages(client: OpenAI, system_prompt: str, user_prompt: str) -> str:
    """
    Ruft die Chat Completions API im messages-Modus auf.
    Übergibt System- und User-Prompt getrennt.
    """
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        temperature=0
    )
    content = resp.choices[0].message.content if resp.choices else ""
    return (content or "").strip()


def main():
    print("[refine.py] Chat Completions API (messages mode), temperature=0")

    # Prüfung, ob API-Schlüssel vorhanden ist
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY wurde nicht gefunden. Bitte als Umgebungsvariable setzen.")

    # Mapping-Ergebnis einlesen
    data = load_json(IN_PATH)

    # Alle Einträge sammeln, bei denen Disassembly-Infos fehlen
    # Alle Einträge ans Modell geben (damit Sprache konsistent wird)
    missing = [
    {
        "id": str(x["id"]),
        "assembly_action": x.get("assembly_action", ""),
        "assembly_description": x.get("assembly_description", ""),
        "disassembly_action": x.get("disassembly_action", ""),
        "disassembly_description": x.get("disassembly_description", ""),
        "note": x.get("note", "")
    }
    for x in data
]


    # Falls keine fehlenden Einträge vorliegen → direkt kopieren
    if not missing:
        Path(OUT_PATH).write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"Keine fehlenden Einträge. Datei unverändert kopiert → {OUT_PATH}")
        return

    # Prompt vorbereiten
    items_json = json.dumps(missing, ensure_ascii=False)
    user_part = PROMPT_USER_TPL.format(items_json=items_json)

    # OpenAI-Client initialisieren
    try:
        client = OpenAI()
    except Exception as e:
        sys.exit(
            "OpenAI-Client konnte nicht initialisiert werden. "
            "Bitte API-Schlüssel prüfen.\n" + str(e)
        )

    # Modell aufrufen
    text = ask_llm_messages(client, PROMPT_SYS, user_part)
    if not text:
        sys.exit("[refine.py] Modellantwort ist leer.")

    # JSON parsen
    try:
        cleaned = strip_code_fences(text)
        fixes = json.loads(cleaned)
        if not isinstance(fixes, list):
            raise ValueError("Antwort ist kein JSON-Array.")

        # Mapping: id → Ergänzungen
        fix_map: dict[str, dict[str, str]] = {}
        for it in fixes:
            if not isinstance(it, dict) or "id" not in it:
                continue

            did = str(it["id"])
            fix_map[did] = {
                "disassembly_action": str(it.get("disassembly_action", "")).strip(),
                "disassembly_description": str(it.get("disassembly_description", "")).strip(),
                "note": str(it.get("note", "")).strip()
            }

    except Exception as e:
        sys.exit(f"[refine.py] Ungültige Modellantwort:\n{text}\nParse-Fehler: {e}")

    # Fehlende Felder auffüllen
    filled = 0
    for x in data:
        fid = str(x["id"])
        fix = fix_map.get(fid)
        if not fix:
            continue

        # disassembly_action
        if x.get("disassembly_action") in (None, "", "--") and fix["disassembly_action"]:
            x["disassembly_action"] = fix["disassembly_action"]
            filled += 1

        # disassembly_description
        if fix["disassembly_description"]:
            x["disassembly_description"] = fix["disassembly_description"]

        # note
        if fix["note"]:
            x["note"] = fix["note"]

    # Ergebnis speichern
    Path(OUT_PATH).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"✅ Verfeinerung abgeschlossen — {filled} Einträge ergänzt → {OUT_PATH}")


if __name__ == "__main__":
    main()
