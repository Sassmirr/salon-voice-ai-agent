from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

print("Listing all registered routes:")
for route in app.routes:
    if hasattr(route, "methods"):
        print(f"{route.methods} {route.path}")
    elif hasattr(route, "path"):
        print(f"MOUNT {route.path}")
    else:
        print(f"OTHER {route}")

# Check if /profile exists
response = client.get("/profile")
print(f"\nGET /profile status: {response.status_code}")
