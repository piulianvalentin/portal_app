import frappe
from frappe.utils.file_manager import save_file

@frappe.whitelist(allow_guest=True)
def register(email, full_name, password, specialty, description=None, phone=None, experience=None):
    if frappe.db.exists("User", email):
        frappe.throw("User already exists")

    # Create disabled user
    user = frappe.get_doc({
        "doctype": "User",
        "email": email,
        "first_name": full_name,
        "enabled": 0,
        "new_password": password,
        "send_welcome_email": 0
    })
    user.insert(ignore_permissions=True)
    user.add_roles("Specialist")

    # Assign role later (not now)
    
    # Create Specialist Profile
    profile = frappe.get_doc({
        "doctype": "Specialist Profil",
        "user": user.name,
        "email": email,
        "full_name": full_name,
        # Romanian field names on the DocType
        "tip_specialist": specialty,
        "descriere_profesionala": description,
        "telefon": phone,
        "ani_experienta": experience,
        "status": "Pending",
    })
    profile.insert(ignore_permissions=True)

    try:
        files = getattr(getattr(frappe, "request", None), "files", None)
        if files:
            studies = files.get("studies")
            if studies:
                content = studies.stream.read()
                save_file(studies.filename, content, "Specialist Profil", profile.name, is_private=1)
    except Exception:
        pass

    email_sent = False
    verify_url = None
    try:
        verify_url = send_verification_email(user)
        email_sent = True
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "send_verification_email failed")

    return {
        "message": "Registration submitted. Please verify your email.",
        "email_sent": email_sent,
        "verify_url": verify_url,
    }

def send_verification_email(user):
    token = frappe.generate_hash(length=32)

    frappe.cache().set_value(
        f"email_verification:{token}",
        user.name,
        expires_in_sec=86400
    )

    # Build link to frontend verification page if configured
    frontend_base = frappe.conf.get("portal_frontend_url") or "http://localhost:3000"
    frontend_base = frontend_base.rstrip("/")
    verify_url = f"{frontend_base}/verify?token={token}"

    message = (
        f"Bună {user.first_name},\n\n"
        "Contul tău de Specialist a fost înregistrat. Te rugăm să verifici adresa de email folosind linkul de mai jos:\n\n"
        f"{verify_url}\n\n"
        "Dacă nu ai solicitat acest cont, ignoră acest mesaj."
    )

    try:
        frappe.logger().info("Sending verification email to %s", user.email)
    except Exception:
        pass

    frappe.sendmail(
        recipients=user.email,
        subject="Verifică adresa ta de email",
        message=message,
        delayed=False,
    )
    frappe.db.commit()
    try:
        frappe.logger().info("Verification email queued/sent to %s", user.email)
    except Exception:
        pass
    return verify_url

@frappe.whitelist(allow_guest=True)
def test_email(email=None):
    if not email:
        email = frappe.form_dict.get("email")
    if not email:
        frappe.throw("Parameter 'email' is required")

    # Send email immediately
    frappe.sendmail(
        recipients=email,
        subject="Test email from Portal",
        content=(
            "Acesta este un email de test trimis din portal.\n\n"
            "Dacă ai primit acest mesaj, configurarea SMTP funcționează."
        ),
        delayed=False,  # send immediately, bypass queue
    )
    frappe.db.commit()
    return {"message": f"Test email sent to {email}"}

@frappe.whitelist(allow_guest=True)
def verify_email(token: str | None = None):
    """Verify email via token stored in cache.
    Enables the user and marks Specialist Profil as Verified if present.
    """
    token = token or frappe.form_dict.get("token")
    if not token:
        frappe.throw("Missing token")

    cache_key = f"email_verification:{token}"
    user_name = frappe.cache().get_value(cache_key)
    if not user_name:
        frappe.throw("Invalid or expired token")

    # Load user (do not auto-enable; verification only flags the profile)
    user = frappe.get_doc("User", user_name)

    # Try to mark Specialist Profil as Verified and set 'verificare_email' checkbox
    try:
        profile_name = frappe.db.get_value("Specialist Profil", {"user": user.name}, "name")
        if profile_name:
            # Set both status and verificare_email if fields exist
            try:
                frappe.db.set_value("Specialist Profil", profile_name, "status", "Verified")
            except Exception:
                pass
            try:
                frappe.db.set_value("Specialist Profil", profile_name, "verificare_email", 1)
            except Exception:
                pass
    except Exception:
        # Ignore if DocType/field doesn't exist
        pass

    # Also try to mark Beneficiar Profil verificare_email if present
    try:
        b_profile = frappe.db.get_value("Beneficiar Profil", {"user": user.name}, "name")
        if b_profile:
            try:
                frappe.db.set_value("Beneficiar Profil", b_profile, "verificare_email", 1)
            except Exception:
                pass
    except Exception:
        pass

    # Clear token and commit
    frappe.cache().delete_value(cache_key)
    frappe.db.commit()

    return {"message": "Email verified successfully.", "user": user.name}





