from twilio.rest import Client
import os
from dotenv import load_dotenv

load_dotenv()

account_sid = os.getenv("TWILIO_ACCOUNT_SID")
auth_token = os.getenv("TWILIO_AUTH_TOKEN")

client = Client(account_sid, auth_token)

call = client.calls.create(
    url="https://prefamiliar-comparably-florrie.ngrok-free.dev/incoming-call",
    to="+918200949984",
    #to="+919998267002",
    from_="+16562680210"
)

print("Call SID:", call.sid)