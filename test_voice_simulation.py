import asyncio
from app.services.conversation_service import handle_conversation

print("\n📞 Salon Voice Agent Simulation Started\n")

# active "caller"
current_user = None


async def chat():
    global current_user

    while True:
        print("\n-----------------------------")

        if not current_user:
            user = input("📱 Enter phone number (or 'exit'): ")

            if user.lower() in ["exit", "quit"]:
                break

            current_user = user.strip()
            print(f"\n✅ Connected as: {current_user}")
            continue

        print(f"\n👤 ({current_user})")

        msg = input("You: ")

        if msg.lower() in ["exit", "quit"]:
            break

        if msg.lower() == "switch":
            current_user = None
            print("\n🔄 Switching user...")
            continue

        try:
            response = await handle_conversation(msg, current_user)
            print(f"🤖 AI: {response}")
        except Exception as e:
            print(f"❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(chat())