"""One Sarvam chat completion call. Reads SARVAM_API_KEY from backend/.env."""
import os

from dotenv import load_dotenv
from sarvamai import SarvamAI

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
response = client.chat.completions(
    model="sarvam-105b-conversations",
    messages=[{"role": "user", "content": "Say hello in one short sentence."}],
)
print(response.choices[0].message.content)
