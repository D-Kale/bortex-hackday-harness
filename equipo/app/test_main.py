"""Self-check for the contract layer: python test_main.py (no n8n needed)."""
import main

calls = []
def fake(t):
    calls.append(t["id"])
    return {"prioridad": "critico", "categoria": "infraestructura", "origen": "llm", "caso_id": 1}

a = main.classify({"id": "T-1", "message": "Se cayo  la red"}, ask=fake)
b = main.classify({"id": "T-2", "message": "se cayo la red"}, ask=fake)
assert a["priority"] == "critical" and not a["duplicate"]
assert b["duplicate"] and b["duplicate_of"] == "T-1" and calls == ["T-1"]

def down(t):
    raise TimeoutError
c = main.classify({"id": "T-3", "message": "otra cosa"}, ask=down)
assert c["degraded"] and c["source"] == "fallback" and c["priority"] == "medium"
print("ok")
