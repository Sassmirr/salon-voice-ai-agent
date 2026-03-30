from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

router = APIRouter()

@router.post("/sms")
async def receive_sms(request: Request):
    form = await request.form()

    from_number = form.get("From")
    body = form.get("Body")

    print(f"📩 SMS from {from_number}: {body}")

    return PlainTextResponse("OK")