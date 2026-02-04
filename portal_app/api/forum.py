import frappe
import json
import os

import requests
from frappe.utils import nowdate


def _roles(user=None):
    return set(frappe.get_roles(user or frappe.session.user))


def _require_role(role: str):
    roles = set(frappe.get_roles(frappe.session.user))
    if role not in roles:
        frappe.throw("Not permitted")


def _openai_api_key():
    return (
        frappe.conf.get("openai_api_key")
        or frappe.conf.get("OPENAI_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("NEXT_PUBLIC_OPENAI_API_KEY")
    )


def _system_prompt(prompt_type: str):
    prompt_type = (prompt_type or "").strip().lower()
    if prompt_type not in {"clarifica", "rezumeaza", "explica", "sugereaza"}:
        frappe.throw("Invalid prompt_type")

    task_map = {
        "clarifica": "Ajută utilizatorul să își clarifice problema și să formuleze întrebări mai clare.",
        "rezumeaza": "Rezumați pe scurt discuția relevantă și punctele cheie pentru utilizator.",
        "explica": "Explică pe înțelesul utilizatorului ideile din răspunsurile umane (fără sfaturi profesionale).",
        "sugereaza": "Sugerează întrebări sau pași pe care utilizatorul îi poate discuta cu un Specialist.",
    }

    return (
        "Ești un asistent AI care ajută un Beneficiar într-un forum cu Specialiști.\n"
        "Reguli obligatorii:\n"
        "- Nu ești Specialist și nu acționezi ca Specialist.\n"
        "- Nu oferi sfaturi profesionale (medicale/psihologice/juridice).\n"
        "- Nu înlocuiești un Specialist. Încurajează utilizatorul să ceară confirmare de la un Specialist.\n"
        "- Fii neutru, suportiv, non-autoritativ.\n"
        "- Nu inventa detalii. Pune întrebări de clarificare când lipsesc informații.\n"
        f"Sarcină: {task_map[prompt_type]}\n"
    )


def _curated_context(thread_doc, last_benef_msg, replies):
    lines = []
    lines.append(f"Categorie (tip): {getattr(thread_doc, 'tip', '') or '-'}")
    lines.append(f"Titlu: {getattr(thread_doc, 'title', '') or '-'}")

    lines.append("\nMesajul Beneficiarului:")
    if last_benef_msg:
        lines.append((last_benef_msg.get("content") or "").strip())
    else:
        lines.append("(Niciun mesaj de la Beneficiar încă)")

    lines.append("\nRăspunsuri umane relevante (1-3):")
    if replies:
        for r in replies:
            author = r.get("author") or ""
            content = (r.get("content") or "").strip()
            lines.append(f"- {author}: {content}")
    else:
        lines.append("(Niciun răspuns uman relevant încă)")

    return "\n".join(lines)


TIP_MAP = {
    "psiholog": "psihologie",
    "avocat": "avocat",
    "indrumator": "indrumare",
}


@frappe.whitelist()
def create_thread(title: str, tip: str | None = None):
    """Beneficiar-only: create a Thread. Requires tip (psihologie/avocat/indrumare)."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    if "Beneficiar" not in _roles(user):
        frappe.throw("Not permitted")

    tip = tip or frappe.form_dict.get("tip")
    if not tip:
        frappe.throw("Missing tip")
    allowed_tips = {"psihologie", "avocat", "indrumare"}
    if tip not in allowed_tips:
        frappe.throw("Invalid tip")

    doc = frappe.get_doc({
        "doctype": "Thread",
        "title": title,
        "author": user,
        "status": "Open",
        "created_on": nowdate(),
        "tip": tip,
    })
    doc.insert(ignore_permissions=True)
    return {"message": "Thread creat", "name": doc.name}


@frappe.whitelist()
def list_threads():
    """Specialist: threads filtered by their Tip Specialist; Beneficiar: own threads."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    roles = _roles(user)

    filters = {}
    if "Specialist" in roles:
        # fetch specialist tip and map to thread tip
        spec_tip = frappe.db.get_value("Specialist Profil", {"user": user}, "tip_specialist")
        mapped = TIP_MAP.get(spec_tip)
        if not mapped:
            # if no mapping, show none
            filters = {"name": "__none__"}
        else:
            filters = {"tip": mapped}
    else:
        # Beneficiar or mixed: show own threads
        filters = {"author": user}

    rows = frappe.get_all(
        "Thread",
        filters=filters,
        fields=["name", "title", "author", "status", "created_on", "tip"],
        order_by="creation desc",
        limit_page_length=200,
    )
    return rows


@frappe.whitelist()
def list_messages(thread: str):
    """List messages of a thread."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")

    rows = frappe.get_all(
        "Message",
        filters={"thread": thread},
        fields=["name", "thread", "author", "content", "creation"],
        order_by="creation asc",
        limit_page_length=500,
    )
    return rows


@frappe.whitelist()
def post_message(thread: str, content: str):
    """Post a message in a thread. Allow Specialists and Beneficiars."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    roles = _roles(user)
    if not ({"Specialist", "Beneficiar"} & roles):
        frappe.throw("Not permitted")

    # Ensure thread exists
    frappe.get_doc("Thread", thread)

    doc = frappe.get_doc({
        "doctype": "Message",
        "thread": thread,
        "author": user,
        "content": content,
    })
    doc.insert(ignore_permissions=True)
    return {"message": "Mesaj postat", "name": doc.name}


@frappe.whitelist()
def list_ai_assists(thread: str):
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Beneficiar")

    t = frappe.get_doc("Thread", thread)
    if getattr(t, "author", None) != user:
        frappe.throw("Not permitted")

    rows = frappe.get_all(
        "Thread AI Assist",
        filters={"thread": thread, "requested_by": user},
        fields=["name", "thread", "requested_by", "trigger_message", "prompt_type", "ai_response", "created_on"],
        order_by="creation desc",
        limit_page_length=50,
    )
    return rows


@frappe.whitelist()
def request_ai_assist(thread: str, prompt_type: str, trigger_message: str | None = None):
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Beneficiar")

    t = frappe.get_doc("Thread", thread)
    if getattr(t, "author", None) != user:
        frappe.throw("Not permitted")

    prompt_type = (prompt_type or frappe.form_dict.get("prompt_type") or "").strip().lower()
    trigger_message = trigger_message or frappe.form_dict.get("trigger_message")
    system = _system_prompt(prompt_type)

    msgs = frappe.get_all(
        "Message",
        filters={"thread": thread},
        fields=["name", "author", "content", "creation"],
        order_by="creation desc",
        limit_page_length=50,
    )

    last_benef = None
    for m in msgs:
        if m.get("author") == user:
            last_benef = m
            break

    replies = []
    if last_benef:
        after = []
        for m in msgs:
            if m.get("author") == user:
                continue
            if m.get("creation") and last_benef.get("creation") and m.get("creation") >= last_benef.get("creation"):
                after.append(m)
        for m in after[:3]:
            replies.append(m)
    if not replies:
        for m in msgs:
            if m.get("author") != user:
                replies.append(m)
            if len(replies) >= 3:
                break

    curated = _curated_context(t, last_benef, list(reversed(replies)) if replies else [])

    api_key = _openai_api_key()
    if not api_key:
        frappe.throw("Missing OpenAI API key")

    payload = {
        "model": "gpt-4o",
        "max_tokens": 500,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": curated},
        ],
    }

    try:
        r = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            data=json.dumps(payload),
            timeout=45,
        )
    except Exception:
        frappe.throw("AI request failed")

    if r.status_code >= 400:
        frappe.throw("AI request failed")

    data = {}
    try:
        data = r.json()
    except Exception:
        data = {}

    ai_text = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""

    assist_doc = frappe.get_doc({
        "doctype": "Thread AI Assist",
        "thread": thread,
        "requested_by": user,
        "trigger_message": trigger_message,
        "prompt_type": prompt_type,
        "ai_response": ai_text,
        "created_on": nowdate(),
    })
    assist_doc.insert(ignore_permissions=True)

    return {
        "name": assist_doc.name,
        "thread": thread,
        "requested_by": user,
        "trigger_message": trigger_message,
        "prompt_type": prompt_type,
        "ai_response": ai_text,
        "created_on": assist_doc.created_on,
    }
