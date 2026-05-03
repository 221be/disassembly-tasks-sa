# refine.py — Chat Completions API (messages-Modus)
from __future__ import annotations
import json, os, re, sys
from pathlib import Path
from openai import OpenAI


IN_PATH = "mapped.json"
OUT_PATH = "refined.json"
MODEL = "gpt-4o"  # Modell beibehalten

# System-Prompt: Rolle und strikte Ausgabestruktur (mit note)
PROMPT_SYS = """You convert assembly steps (German) into disassembly actions
and add one short practical note (tool/safety/sequence).

Return ONLY JSON with fields:
- id (int)
- disassembly_action (string)
- note (string)

Keep ids. One best disassembly action per item.
Use concise, professional technical German.
No explanations, no markdown, no code fences."""

# User-Prompt-Vorlage: beschreibt die Aufgabe (disassembly_action + note)
PROMPT_USER_TPL = """Fülle die fehlenden Demontage-Handlungen (disassembly_action == "--")
und ergänze zu jedem Eintrag eine kurze praktische Notiz (z.B. Werkzeug, Reihenfolge, Sicherheitshinweis).

Gib ausschließlich ein JSON-Array zurück.

Beispiele:
- "verschrauben" -> disassembly_action: "Schraubverbindung lösen", note: "Schrauben über Kreuz lösen; Drehmomentvorgaben beachten."
- "Kleben" -> disassembly_action: "Klebverbindung lösen", note: "Klebfuge lokal erwärmen und Lösungsmittel geeignet dosieren."

INPUT: {items_json}"""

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
        # deterministisch
        temperature=0,
    )
    # Inhalt der ersten Antwortnachricht extrahieren
    content = resp.choices[0].message.content if resp.choices else ""
    return (content or "").strip()

def main():
    print("[refine.py] Chat Completions API (messages mode), temperature=0")

    # Prüfung, ob API-Schlüssel vorhanden ist
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY wurde nicht gefunden. Bitte als Umgebungsvariable setzen.")

    # Mapping-Ergebnis einlesen
    data = load_json(IN_PATH)

    # Alle Einträge sammeln, bei denen Demontageaktion ODER Note noch fehlt
    missing = [
        {
            "id": int(x["id"]),
            "assembly_action": x.get("assembly_action", ""),
            "disassembly_action": x.get("disassembly_action", ""),
            "note": x.get("note", ""),
        }
        for x in data
        if (
            x.get("disassembly_action") in (None, "", "--")
            or x.get("note") in (None, "", "--")
        )
    ]

    # Falls keine fehlenden Einträge vorliegen → direkt kopieren
    if not missing:
        Path(OUT_PATH).write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"Keine fehlenden Einträge. Datei unverändert kopiert → {OUT_PATH}")
        return

    # Fehlende / zu vervollständigende Einträge als JSON für den Prompt vorbereiten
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

    # Modell aufrufen (messages-Modus)
    text = ask_llm_messages(client, PROMPT_SYS, user_part)
    if not text:
        sys.exit("[refine.py] Modellantwort ist leer.")

    # Modellantwort als JSON parsen
    try:
        cleaned = strip_code_fences(text)
        fixes = json.loads(cleaned)
        if not isinstance(fixes, list):
            raise ValueError("Antwort ist kein JSON-Array.")

        # Mapping: id → {disassembly_action, note}
        fix_map: dict[int, dict[str, str]] = {}
        for it in fixes:
            if not isinstance(it, dict) or "id" not in it:
                continue
            did = int(it["id"])
            da = str(it.get("disassembly_action", "")).strip()
            note = str(it.get("note", "")).strip()
            if da or note:
                fix_map[did] = {
                    "disassembly_action": da,
                    "note": note,
                }

    except Exception as e:
        sys.exit(f"[refine.py] Ungültige Modellantwort:\n{text}\nParse-Fehler: {e}")

    # Fehlende Felder auffüllen
    filled = 0
    for x in data:
        fid = int(x["id"])
        fix = fix_map.get(fid)
        if not fix:
            continue

        # disassembly_action ergänzen, falls fehlt
        if x.get("disassembly_action") in (None, "", "--") and fix.get("disassembly_action"):
            x["disassembly_action"] = fix["disassembly_action"]
            filled += 1

        # note ergänzen, falls fehlt
        if x.get("note") in (None, "", "--") and fix.get("note"):
            x["note"] = fix["note"]

    # Ergebnis speichern
    Path(OUT_PATH).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"✅ Verfeinerung abgeschlossen — {filled} Einträge ergänzt → {OUT_PATH}")

if __name__ == "__main__":
    main()
