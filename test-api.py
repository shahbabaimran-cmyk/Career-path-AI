from sambanova import SambaNova
from dotenv import load_dotenv

load_dotenv()

client = SambaNova(
    api_key=samba_api_key,
    base_url="https://api.sambanova.ai/v1",
)

response = client.chat.completions.create(
    model="GLM-5.3",
    messages=[{"role":"system","content":"You are a helpful assistant"},{"role":"user","content":"Hello!"}],
    temperature=0.1,
    top_p=0.1
)

print(response.choices[0].message.content)