# google_client.py
import gspread
from oauth2client.service_account import ServiceAccountCredentials

scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]

creds = ServiceAccountCredentials.from_json_keyfile_name(
    r"C:\Python\narutobot-428319-ff970a0a175e.json",  # your full path
    scope
)

client = gspread.authorize(creds)
