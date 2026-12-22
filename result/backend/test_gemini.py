import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("LOI: Khong tim thay GEMINI_API_KEY")
    exit(1)

client = genai.Client(api_key=api_key)

try:
    print("Dang kiem tra ket noi Gemini...")

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=(
            "Xin chào, bạn là trợ lý MediCare. "
            "Hãy giới thiệu bản thân bằng tiếng Việt "
            "trong 3 câu ngắn gọn."
        )
    )

    print("\nKET NOI THANH CONG!")
    print(response.text)

except Exception as e:
    print("LOI:", e)