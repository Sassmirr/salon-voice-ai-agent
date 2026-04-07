from app.models.call_log import CallLog

def save_call_log(db, phone, duration, intent, status, transcript):
    """
    Saves a call log using SQLAlchemy ORM to ensure default values (like timestamp) are applied.
    """
    new_log = CallLog(
        phone=phone,
        duration=duration,
        intent=intent,
        status=status,
        transcript=transcript
    )
    db.add(new_log)
    db.commit()
    db.refresh(new_log)
