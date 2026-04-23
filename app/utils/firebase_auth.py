import os
import firebase_admin
from firebase_admin import credentials

def initialize_firebase():
    """
    Initializes Firebase Admin SDK using environment variables.
    Supports either a full JSON path/string or individual components.
    """
    if firebase_admin._apps:
        return firebase_admin.get_app()

    service_account_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON_PATH")
    
    if service_account_path and os.path.exists(service_account_path):
        cred = credentials.Certificate(service_account_path)
    else:
        # Fallback to manual components from .env
        service_account_info = {
            "type": "service_account",
            "project_id": os.getenv("FIREBASE_PROJECT_ID"),
            "private_key_id": os.getenv("FIREBASE_PRIVATE_KEY_ID"),
            "private_key": os.getenv("FIREBASE_PRIVATE_KEY", "").replace("\\n", "\n"),
            "client_email": os.getenv("FIREBASE_CLIENT_EMAIL"),
            "client_id": os.getenv("FIREBASE_CLIENT_ID"),
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
            "client_x509_cert_url": os.getenv("FIREBASE_CLIENT_CERT_URL")
        }
        
        # Check if we have the critical fields
        if all([service_account_info["project_id"], service_account_info["private_key"], service_account_info["client_email"]]):
            cred = credentials.Certificate(service_account_info)
        else:
            print("[FAIL] Firebase service account credentials not fully configured.")
            return None

    print(f"[OK] Firebase Admin initialized for project: {service_account_info.get('project_id') if not service_account_path else 'from file'}")
    return firebase_admin.initialize_app(cred)

# Initialize on import
firebase_app = initialize_firebase()
