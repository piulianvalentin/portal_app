import frappe


def ensure_role(role_name: str):
    if not frappe.db.exists("Role", role_name):
        role = frappe.get_doc({
            "doctype": "Role",
            "role_name": role_name,
            "desk_access": 0,
        })
        role.insert(ignore_permissions=True)


def _frontend_base_url():
    base = frappe.conf.get("portal_frontend_url") or "http://localhost:3000"
    return base.rstrip("/")


def send_verification_email(user):
    token = frappe.generate_hash(length=32)
    frappe.cache().set_value(f"email_verification:{token}", user.name, expires_in_sec=86400)
    verify_url = f"{_frontend_base_url()}/verify?token={token}"

    message = (
        f"Bună {user.first_name},\n\n"
        "Contul tău a fost creat. Te rugăm să verifici adresa de email folosind linkul de mai jos:\n\n"
        f"{verify_url}\n\n"
        "Dacă nu ai solicitat acest cont, ignoră acest mesaj."
    )

    frappe.sendmail(
        recipients=user.email,
        subject="Verifică adresa ta de email",
        message=message,
        delayed=False,
    )
    frappe.db.commit()
    return verify_url


@frappe.whitelist(allow_guest=True)
def register(email, full_name, password, gender, address, phone, age):
    # Create active user with Beneficiar role and Beneficiar Profil, then send verification email
    if frappe.db.exists("User", email):
        frappe.throw("User already exists")

    ensure_role("Beneficiar")

    user = frappe.get_doc({
        "doctype": "User",
        "email": email,
        "first_name": full_name,
        "enabled": 1,
        "new_password": password,
        "send_welcome_email": 0,
        "roles": [
            {"role": "Beneficiar"}
        ],
    })
    user.insert(ignore_permissions=True)

    profile = frappe.get_doc({
        "doctype": "Beneficiar Profil",
        "user": user.name,
        "email": email,
        "full_name": full_name,
        # Romanian field names on the DocType
        "gen": gender,
        "adresa": address,
        "telefon": phone,
        "varsta": age,
        "verificare_email": 0,
    })
    profile.insert(ignore_permissions=True)

    email_sent = False
    verify_url = None
    try:
        verify_url = send_verification_email(user)
        email_sent = True
    except Exception:
        frappe.log_error(frappe.get_traceback(), "send_verification_email (beneficiar) failed")

    return {
        "message": "Beneficiar account created. Please verify your email.",
        "email_sent": email_sent,
        "verify_url": verify_url,
    }
