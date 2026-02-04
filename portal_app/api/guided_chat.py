import json

import frappe
from frappe.utils import nowdate


def _require_role(role: str):
    roles = set(frappe.get_roles(frappe.session.user))
    if role not in roles:
        frappe.throw("Not permitted")


@frappe.whitelist()
def get_config():
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Beneficiar")

    doc = frappe.get_single("Guided Chat Configuration")
    init_message = doc.get("init_message")
    context = doc.get("context")

    return {
        "init_message": init_message,
        "context": context,
    }


@frappe.whitelist()
def start_session():
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Beneficiar")

    cfg = get_config()
    init_message = cfg.get("init_message") or ""

    conversation = [{"role": "assistant", "content": init_message}]

    doc = frappe.get_doc({
        "doctype": "Guided Chat Session",
        "author": user,
        "started_on": nowdate(),
        "conversation": json.dumps(conversation, ensure_ascii=False),
    })
    doc.insert(ignore_permissions=True)

    return {
        "session": doc.name,
        "conversation": conversation,
    }


@frappe.whitelist()
def get_session(name: str):
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Beneficiar")

    doc = frappe.get_doc("Guided Chat Session", name)
    if doc.get("author") != user:
        frappe.throw("Not permitted")

    raw = doc.get("conversation") or "[]"
    try:
        conversation = json.loads(raw)
    except Exception:
        conversation = []

    return {
        "session": doc.name,
        "conversation": conversation,
    }


@frappe.whitelist()
def save_session(name: str, conversation_json: str):
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Beneficiar")

    doc = frappe.get_doc("Guided Chat Session", name)
    if doc.get("author") != user:
        frappe.throw("Not permitted")

    doc.conversation = conversation_json
    doc.save(ignore_permissions=True)

    return {"message": "Saved", "session": doc.name}
