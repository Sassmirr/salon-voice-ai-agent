import asyncio
from app.services.conversation_service import handle_conversation
from app.config.database import SessionLocal
from app.models.appointment import Appointment

SESSION_ID = "8200949984"


async def run_test():
    print("\n🧪 DB Test Started\n")

    # Simulate full booking flow
    messages = [
        "I want a haircut",
        "tomorrow",
        "5pm",
        "My name is Sam",
        "yes confirm it"
    ]

    for msg in messages:
        print(f"👤 You: {msg}")
        response = await handle_conversation(msg, SESSION_ID)
        print(f"🤖 AI: {response}\n")

    # 🔍 Check database
    print("\n🔍 Checking PostgreSQL...\n")

    db = SessionLocal()
    try:
        bookings = db.query(Appointment).all()

        if not bookings:
            print("❌ No bookings found in DB")
            return

        print(f"✅ Found {len(bookings)} booking(s):\n")

        for b in bookings:
            print(f"""
🧾 Booking:
ID: {b.id}
Name: {b.name}
Service: {b.service}
Date: {b.date}
Time: {b.time}
Created: {b.created_at}
""")

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(run_test())