import frappe
from frappe.utils import nowdate


def _require_role(role: str):
    roles = set(frappe.get_roles(frappe.session.user))
    if role not in roles:
        frappe.throw("Not permitted")


@frappe.whitelist()
def current_user_info():
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")

    user_doc = frappe.get_doc("User", user)
    full_name = getattr(user_doc, "full_name", None)
    if not full_name:
        parts = [getattr(user_doc, "first_name", None), getattr(user_doc, "last_name", None)]
        full_name = " ".join([p for p in parts if p])
    if not full_name:
        full_name = user
    return {
        "user": user,
        "full_name": full_name,
        "roles": frappe.get_roles(user),
    }


@frappe.whitelist()
def create(description: str):
    """Create a Cerere for current user (Beneficiar)."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    # Ensure only Beneficiar can create
    _require_role("Beneficiar")

    doc = frappe.get_doc({
        "doctype": "Cerere",
        "user": user,
        "data": nowdate(),
        "status": "Pending",
        "descriere": description,
    })
    doc.insert(ignore_permissions=True)
    return {"message": "Cerere creată", "name": doc.name}


@frappe.whitelist()
def list_my():
    """List Cereri for current Beneficiar user."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Beneficiar")

    rows = frappe.get_all(
        "Cerere",
        filters={"user": user},
        fields=["name", "user", "data", "status", "descriere", "asignat"],
        order_by="creation desc",
        limit_page_length=100,
    )
    return rows


@frappe.whitelist()
def list_open():
    """List Pending or Assigned-to-me Cereri for Specialists."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Specialist")

    rows = frappe.get_all(
        "Cerere",
        filters=[["status", "in", ["Pending", "Assigned"]]],
        fields=["name", "user", "data", "status", "descriere", "asignat"],
        order_by="creation desc",
        limit_page_length=100,
    )
    return rows


@frappe.whitelist()
def assign_to_me(name: str):
    """Assign a Pending Cerere to current Specialist."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Specialist")

    doc = frappe.get_doc("Cerere", name)
    if doc.status not in ("Pending", "Assigned"):
        frappe.throw("Cererea nu poate fi asignată în acest stadiu")

    # If unassigned or assigned to me, set me as asignat
    if not getattr(doc, "asignat", None) or doc.asignat == user or doc.status == "Pending":
        doc.asignat = user
        doc.status = "Assigned"
        doc.save(ignore_permissions=True)
    return {"message": "Asignat", "name": doc.name, "asignat": doc.asignat, "status": doc.status}


@frappe.whitelist()
def list_assigned_to_me():
    """List Cereri assigned to current Specialist."""
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Not logged in")
    _require_role("Specialist")

    rows = frappe.get_all(
        "Cerere",
        filters={"asignat": user},
        fields=["name", "user", "data", "status", "descriere", "asignat"],
        order_by="creation desc",
        limit_page_length=100,
    )
    return rows
