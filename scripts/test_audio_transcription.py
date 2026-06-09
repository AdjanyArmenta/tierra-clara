from dotenv import load_dotenv
load_dotenv()

from google import genai
from google.genai import types
from pathlib import Path

AUDIO_PATH = "data/demo/demo_audio.mp3" 

audio_bytes = Path(AUDIO_PATH).read_bytes()

client = genai.Client()

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=[
        types.Part.from_bytes(
            data=audio_bytes,
            mime_type="audio/mp3"
        ),
        "Transcribe este audio en español. Si menciona números o cantidades específicas, transcríbelos como números, no palabras. Devuelve solo la transcripción, sin comentarios adicionales.",
    ],
)

print("=" * 60)
print("TRANSCRIPCIÓN GEMINI:")
print("=" * 60)
print(response.text)
print("=" * 60)