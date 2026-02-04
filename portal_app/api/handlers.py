import frappe


def handle_specialist_status_before_save(doc, method=None):
    """Hook handler to react to Specialist Profil status changes.
    This avoids import-path issues with the DocType package by living in api/.
    """
    # Only act for the correct doctype
    if doc.doctype != "Specialist Profil":
        return

    try:
        prev_status = frappe.db.get_value(doc.doctype, doc.name, "status") if doc.name else None
    except Exception:
        prev_status = None

    if prev_status is not None and prev_status != doc.status:
        try:
            frappe.logger().info(
                "[SpecialistProfil.api.hook] status changed: %s -> %s on %s", prev_status, doc.status, doc.name
            )
            frappe.msgprint(f"(hook) Status changed: {prev_status} -> {doc.status}")
            frappe.log_error(f"(hook) status changed: {prev_status} -> {doc.status}", "SpecialistProfilHook")
        except Exception:
            pass

        if doc.status == "Approved":
            try:
                user = frappe.get_doc("User", doc.user)
                if not user.enabled:
                    user.enabled = 1
                    user.save(ignore_permissions=True)
                frappe.sendmail(
                    recipients=user.email,
                    subject="Your Specialist account has been approved",
                    content=(
                        f"Hello {user.first_name},\n\n"
                        "Your Specialist profile has been approved.\n"
                        "You can now log in and use your account.\n\n"
                        "Best regards,\n"
                        "The Team"
                    ),
                    delayed=False,
                )
            except Exception:
                frappe.log_error(frappe.get_traceback(), "SpecialistProfil approve (api hook)")

        elif doc.status == "Denied":
            try:
                user = frappe.get_doc("User", doc.user)
                if user.enabled:
                    user.enabled = 0
                    user.save(ignore_permissions=True)
                reason = getattr(doc, "rejection_reason", None) or (
                    "Unfortunately, your application was not approved."
                )
                frappe.sendmail(
                    recipients=user.email,
                    subject="Your Specialist account application",
                    content=(
                        f"Hello {user.first_name},\n\n"
                        "Thank you for your interest.\n\n"
                        f"Status: Rejected\n\n"
                        f"Reason:\n{reason}\n\n"
                        "You may contact us for further information.\n\n"
                        "Best regards,\n"
                        "The Team"
                    ),
                    delayed=False,
                )
            except Exception:
                frappe.log_error(frappe.get_traceback(), "SpecialistProfil deny (api hook)")
