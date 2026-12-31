"""Hand-built tool-calling agent over the real-estate data.

The LLM (llama3.1 via llm-gateway) only DECIDES which tool to call.
This file RUNS the tools against Postgres and feeds the results back.

    python3 -m app.agent "Show me 3 bedroom houses under 650000 pounds"
"""
import json, sys, time,os
import requests
from app.search import filter_properties, hybrid_search


GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:4000/v1/chat/completions")
API_KEY = os.getenv("GATEWAY_KEY")          # no default: fail loudly if missing
MODEL = os.getenv("GATEWAY_MODEL", "llama3.1")
MAX_STEPS = 5          # guardrail: stop runaway tool loops

SYSTEM = (
    "You are a property search assistant for 12 property brochures. "
    "Use filter_properties for exact numbers (bedrooms, price, postcode). "
    "Use search_documents for descriptive features (garden, renovation, schools, lease). "
    "Only mention properties that appear in tool results, using their source file name. "
    "If nothing matches, say so."
)

TOOLS = [
    {"type": "function", "function": {
        "name": "filter_properties",
        "description": "Exact filter on structured fields: minimum bedrooms, price range, postcode prefix.",
        "parameters": {"type": "object", "properties": {
            "beds": {"type": "integer", "description": "minimum number of bedrooms"},
            "max_price": {"type": "integer", "description": "maximum price in pounds"},
            "min_price": {"type": "integer", "description": "minimum price in pounds"},
            "postcode": {"type": "string", "description": "postcode or prefix, e.g. KT12"}}}}},
    {"type": "function", "function": {
        "name": "search_documents",
        "description": "Search brochure text by meaning, for descriptive features.",
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string"}}, "required": ["question"]}}},
]


def clean_filter_args(args):
    """LLM arguments arrive messy: numbers as strings ("3"), empty strings ("").

    YOU WRITE THIS. Return a new dict that:
      - converts beds, max_price, min_price to int, when present and not empty
      - keeps postcode only if it is a non-empty string
      - drops everything else
    Test: clean_filter_args({"beds": "3", "max_price": "650000", "postcode": ""})
          == {"beds": 3, "max_price": 650000}
    """
    cleared_filter_text={}
    for key in ["beds", "max_price", "min_price"]:
        value=args.get(key)
        if value not in (None,""):
         cleared_filter_text[key] = int(value)
    postcode=args.get("postcode")
    if postcode not in (None,""):
        cleared_filter_text["postcode"]=postcode
    return cleared_filter_text
        


def run_tool(name, args):
    """Run the tool the model asked for, against the real data."""
    if name == "filter_properties":
        rows = filter_properties(**clean_filter_args(args))
        return [{"source": s, "beds": b, "price": p, "postcode": pc, "tenure": t}
                for s, b, p, pc, t in rows]
    if name == "search_documents":
        return [{"source": s, "text": c[:300]}
                for s, c in hybrid_search(args.get("question", ""), k=5)]
    return {"error": f"unknown tool: {name}"}


def call_llm(messages):
    t0 = time.perf_counter()
    r = requests.post(GATEWAY, headers={"Authorization": f"Bearer {API_KEY}"},
                      json={"model": MODEL, "messages": messages, "tools": TOOLS},
                      timeout=180)
    r.raise_for_status()
    return r.json(), (time.perf_counter() - t0) * 1000


def ask(question):
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": question}]
    trace = []                                    # one entry per LLM call: the raw data for agent eval

    for step in range(1, MAX_STEPS + 1):
        resp, ms = call_llm(messages)
        msg = resp["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        trace.append({"step": step, "latency_ms": round(ms),
                      "tokens": resp.get("usage", {}).get("total_tokens"),
                      "tools": [c["function"]["name"] for c in calls]})
        messages.append(msg)

        if not calls:                             # plain text = final answer
            return msg.get("content"), trace

        for c in calls:                           # the model asked for tools: run each one
            name = c["function"]["name"]
            args = json.loads(c["function"]["arguments"] or "{}")
            print(f"  step {step}: {name}({args})")
            result = run_tool(name, args)
            messages.append({"role": "tool", "tool_call_id": c["id"],
                             "content": json.dumps(result, default=str)})

    return "Stopped: reached MAX_STEPS without a final answer.", trace


if __name__ == "__main__":
    answer, trace = ask(" ".join(sys.argv[1:]))
    print("\nANSWER:\n" + str(answer))
    print("\nTRACE:")
    for t in trace:
        print(" ", t)