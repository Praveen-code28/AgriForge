import asyncio
import logging
import sys

logging.basicConfig(level=logging.INFO)

sys.path.append('d:/AgriForge/backend/app')
from backend.app.llm.provider import get_llm

llm = get_llm()
if llm is None:
    print("LLM is None!")
    sys.exit(1)

print("LLM model:", llm.model)
print("LLM kwargs:", getattr(llm, "kwargs", None))
print("LLM base_url:", getattr(llm, "base_url", None))

try:
    print("Making LLM call...")
    res = llm.call([
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Say hello in one word."}
    ])
    print("Result:", res)
except Exception as e:
    import traceback
    traceback.print_exc()
