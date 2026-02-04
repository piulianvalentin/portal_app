@frappe.whitelist(allow_guest=True)
def verify_email(token):
    user_name = frappe.cache().get_value(f"email_verification:{token}")
    if not user_name:
        frappe.throw("Invalid or expired token")

    profile = frappe.get_doc("Specialist Profile", {"user": user_name})
    profile.email_verified = 1
    profile.save(ignore_permissions=True)

    return "Email verified. Await admin approval."
