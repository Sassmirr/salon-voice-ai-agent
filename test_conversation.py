import asyncio
from app.services.conversation_service import handle_conversation

# simulate one user session
SESSION_ID = "test_user"


async def run_test():
    print("\n🤖 Salon AI Test Started\n")

    while True:
        user_input = input("👤 You: ")

        if user_input.lower() in ["exit", "quit"]:
            break

        response = await handle_conversation(user_input, SESSION_ID)

        print("🤖 AI:", response)


if __name__ == "__main__":
    asyncio.run(run_test())