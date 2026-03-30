from pymongo import MongoClient
import os

client = MongoClient(os.getenv("MONGO_URI"))

db = client["salon_ai"]

appointments = db["appointments"]