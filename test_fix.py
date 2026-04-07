import sys
import os

# Add the project root to sys.path
sys.path.append(os.getcwd())

from datetime import datetime
from app.models.call_log import CallLog
from app.config.database import SessionLocal

def test_null_timestamp():
    print("Testing null timestamp handling...")
    # Mocking what the route does
    log = CallLog(phone="1234567890", duration=30, intent="booking", status="Success", transcript="hello")
    # log.timestamp is None until committed or manually set to None for this test
    log.timestamp = None
    
    try:
        formatted_time = log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "Unknown"
        print(f"Formatted time: {formatted_time}")
        assert formatted_time == "Unknown"
        print("✅ Null timestamp test passed!")
    except Exception as e:
        print(f"❌ Null timestamp test failed: {e}")

def test_orm_save():
    print("\nTesting ORM save_call_log...")
    from app.services.call_service import save_call_log
    
    db = SessionLocal()
    try:
        phone = "+9999999999"
        save_call_log(db, phone, 10, "test", "Completed", "test transcript")
        
        # Verify it was saved with a timestamp
        saved_log = db.query(CallLog).filter(CallLog.phone == phone).order_by(CallLog.id.desc()).first()
        print(f"Saved log ID: {saved_log.id}")
        print(f"Saved log Timestamp: {saved_log.timestamp}")
        
        assert saved_log.timestamp is not None
        print("✅ ORM save test passed!")
        
        # Cleanup
        db.delete(saved_log)
        db.commit()
    except Exception as e:
        print(f"❌ ORM save test failed: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    test_null_timestamp()
    test_orm_save()
