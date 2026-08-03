import asyncio
import httpx
import traceback

async def test_direct():
    url = "http://localhost:11434/api/generate"
    # Test without prefix
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json={
                "model": "qwen2.5:7b",
                "prompt": "tomato early_blight. Weather: 28C, 85% humidity. Impact?",
                "stream": False
            })
            print("Without prefix status:", resp.status_code)
            print("Without prefix body:", resp.text[:200])
    except Exception as e:
        print("Without prefix exception:", type(e), e)
        traceback.print_exc()

asyncio.run(test_direct())
