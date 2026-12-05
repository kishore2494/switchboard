"""The Orchestrator's six abilities. This list never grows, whatever the size of the catalog.

They are plain function-calling definitions, so the same six serve the LangGraph Orchestrator and
the northbound MCP server (switchboard/mcp_server.py).
"""

ABILITY_TOOLS = [
    {"type": "function", "function": {
        "name": "find",
        "description": "Ask the Tool Finder for a short ordered plan of tools that achieves a goal, and what is still missing. "
                       "Use before execute whenever the next action needs an API.",
        "parameters": {"type": "object", "properties": {
            "goal": {"type": "string", "description": "What the user wants, in one sentence."},
            "reasoning": {"type": "string", "description": "Why, and anything that narrows the choice (what exists already, what is unclear)."},
            "known": {"type": "object", "description": "Values the user gave: amounts, emails, ids, names. Copy them exactly."},
            "wished_tool": {"type": "string", "description": "The tool you wish existed, as 'name(input, input)'. Used as an extra search query."},
            "feedback": {"type": "string", "description": "Only when re-planning: what was wrong with the previous plan."},
            "exclude": {"type": "array", "items": {"type": "string"}, "description": "Tool ids the previous plan got wrong."}},
            "required": ["goal"]}}},
    {"type": "function", "function": {
        "name": "execute",
        "description": "Run the next step of the current plan. Code fills inputs, checks them, asks the user to approve risky calls, and stores the result as a table.",
        "parameters": {"type": "object", "properties": {
            "step": {"type": "integer", "description": "Index of the plan step to run (0-based)."},
            "inputs": {"type": "object", "description": "Inputs you are sure of. Use 'ref(r1).field' to pass a value from an earlier result. Never invent ids or amounts."}},
            "required": ["step"]}}},
    {"type": "function", "function": {
        "name": "query_results",
        "description": "Read-only SQL (DuckDB) over earlier results. Tables are named r1, r2, ... Use it for totals, counts, filters: never add numbers yourself.",
        "parameters": {"type": "object", "properties": {"sql": {"type": "string", "description": "One SELECT statement."}}, "required": ["sql"]}}},
    {"type": "function", "function": {
        "name": "ask_user",
        "description": "Ask the user one clear question when something only they can supply is missing or ambiguous. The run pauses until they answer.",
        "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}},
    {"type": "function", "function": {
        "name": "search_docs",
        "description": "Ask the Knowledge Agent a question about PayPal behaviour, error codes, policies or the merchant handbook. Answers come with citations.",
        "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}},
    {"type": "function", "function": {
        "name": "search_system",
        "description": "Questions about this system: which tools exist for an area, the status of an earlier request, what was done and who approved it.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]

ANSWER_TOOL = {"type": "function", "function": {
    "name": "answer",
    "description": "Finish: reply to the user. Use only facts from results, SQL output or cited documents.",
    "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}}

ABILITY_NAMES = [t["function"]["name"] for t in ABILITY_TOOLS]
