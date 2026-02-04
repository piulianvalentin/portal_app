import frappe
from frappe.model.document import Document


class SpecialistProfil(Document):
    def before_save(self):
        # Detect status change before saving using has_value_changed
        if not self.is_new() and self.has_value_changed("status"):
            if self.status == "Approved":
                self.approve_specialist()
            elif self.status == "Denied":
                self.reject_specialist()

    def approve_specialist(self):
        user = frappe.get_doc("User", self.user)

        if not user.enabled:
            user.enabled = 1
            user.save(ignore_permissions=True)

        # Send approval email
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

    def reject_specialist(self):
        user = frappe.get_doc("User", self.user)

        # Ensure user remains disabled
        if user.enabled:
            user.enabled = 0
            user.save(ignore_permissions=True)

        reason = self.rejection_reason or "Unfortunately, your application was not approved."

        # Send rejection email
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


# Hook handler used via hooks.py doc_events to ensure the automation runs even if the
# Python controller class is not attached by Frappe for some reason.
def handle_before_save(doc, method=None):
    prev_status = frappe.db.get_value(doc.doctype, doc.name, "status") if doc.name else None

    # Only act when an existing doc changes status
    if prev_status is not None and prev_status != doc.status:
        # Approved: enable user and send approval email
        if doc.status == "Approved":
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

        # Denied: ensure user stays disabled and send denial email
        elif doc.status == "Denied":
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
