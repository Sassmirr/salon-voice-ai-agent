import traceback
import asyncio

async def main():
    try:
        from app.services.conversation_service import handle_conversation
        print("Import successful!")
    except Exception as e:
        print("Error during import:")
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(main())
