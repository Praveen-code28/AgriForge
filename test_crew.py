import asyncio, json, sys
sys.path.append('d:/AgriForge/backend/app')
from crew.agriforge_crew import AgriForgeCrew

class DummyAgents:
    llm = None

crew = AgriForgeCrew(DummyAgents())

disease_result = {'primary': {'plant': 'Tomato', 'disease': 'leaf_mold', 'confidence': 0.95}}
weather_result = {'current_weather': {'temperature': 25, 'humidity': 80, 'condition': 'rain', 'rainfall': 10}}
treatment_result = {}

result = asyncio.run(crew.run_async(disease_result, weather_result, treatment_result))
print(json.dumps(result, indent=2))
