from pydantic import BaseModel
from typing import Optional


class AIResponse(BaseModel):
    message: Optional[str] = None
    intent: Optional[str] = None
    service: Optional[str] = None
    date: Optional[str] = None
    time: Optional[str] = None
    name: Optional[str] = None
    confirmed: Optional[bool] = None