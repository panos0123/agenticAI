"""
    export ANTHROPIC_API_KEY=your_key_here

    python memory_agent.py
It's a research agent that remembers past sessions. Each run has three phases:

1. Before the conversation: recall. It takes the user's question and searches two Chroma collections for related items:
episodic: summaries of this user's earlier sessions (filtered by user_id).
semantic: general knowledge chunks, shared by everyone. This collection is empty in your setup, because nothing in the script fills it.

Whatever it finds is pasted into the system prompt under headings like "PAST SESSIONS" and "RELEVANT KNOWLEDGE",
 so Claude starts the conversation already knowing it.
2. During the conversation: the usual tool loop. Claude can request search_news, your code runs tavily.search, 
and the results go back, until Claude gives its final answer (end_turn).
3. After the conversation: remember. summarize_session asks the cheap Haiku model to condense the whole exchange 
into a short summary: the questions, the key facts, the user's preferences, and the open threads. save_episodic
 stores that summary in Chroma, tagged with the user id, session id, and timestamp.

The next time the user asks something related, phase 1 finds that summary by meaning (embeddings, not keywords) 
and injects it. That's how the agent seems to remember earlier sessions.

The model itself has no memory: each API call starts from nothing, and your Python variables vanish 
when the program ends. Anything the agent should know next week has to be saved somewhere that survives the program closing.
That's what chromadb.PersistentClient(path=...) does.


  Why we use only SCHEMA and not defined the function search_news ?
  code only uses if block.type == "tool_use":, and we simply need to search by tavily, if we had 2 different toold, we needed to also check the block.name to see which function to call.
  The schema is used by the model to indicate how to structure the output.
  block.type == "tool_use" only tells you that Claude is requesting some tool. With a single tool, that's enough, because there's only one thing it could be asking for. With two or more, you also need block.name to know which one:


for block in response.content:
    if block.type == "tool_use":
        if block.name == "search_news":
            result = tavily.search(query=block.input["query"], ...)["results"]
        elif block.name == "calculate":
            result = calculate(**block.input)
        else:
            result = {"error": f"unknown tool {block.name}"}
"""

import json
import uuid
import anthropic
import chromadb
from tavily import TavilyClient
from datetime import datetime
import os

client = anthropic.Anthropic()
tavily = TavilyClient()
chroma = chromadb.PersistentClient(path="/tmp/agent_memory")  # persistent storage
# to find the drive where it saves, do:
print(os.path.abspath("/tmp/agent_memory"))

episodic_store = chroma.get_or_create_collection("episodic")
semantic_store = chroma.get_or_create_collection("semantic")


def retrieve_episodic(query: str, user_id: str, k: int = 3) -> list[str]:
    results = episodic_store.query(
        query_texts=[query],
        n_results=k,
        where={"user_id": user_id},  # metadata filter: only this user's memories
    )
    return results["documents"][0] if results["documents"] else []


def save_episodic(summary: str, user_id: str, session_id: str) -> None:
    episodic_store.add(
        documents=[summary],
        metadatas=[{"user_id": user_id, "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat(),
                    "embedding_model": "chroma-default-v1"}],  # track embedding model version
        ids=[session_id],
    )


def retrieve_semantic(query: str, k: int = 4) -> list[str]:
    results = semantic_store.query(query_texts=[query], n_results=k)
    return results["documents"][0] if results["documents"] else []


def summarize_session(messages: list[dict]) -> str:  # session summarization
    summary_prompt = (
        "Review the following conversation and extract: "
        "(1) the main research questions asked, "
        "(2) key facts or conclusions reached, "
        "(3) any user preferences expressed, "
        "(4) open threads that were not fully resolved. "
        "Be specific. Do not summarize vaguely. Output plain text, max 300 words."
    )
    response = client.messages.create(
        model="claude-haiku-5-5",  # cheaper model for summarization
        max_tokens=2048,
        system=summary_prompt,
        messages=[{"role": "user", "content": json.dumps(messages)[:30000]}],
    )
    text = "".join(b.text for b in response.content if b.type == "text")
    if not text:
        raise RuntimeError(
            f"No summary text. stop_reason={response.stop_reason}, "
            f"blocks={[b.type for b in response.content]}"
        )
        
    return text


SEARCH_TOOL = {
    "name": "search_news",
    "description": (
        "Search recent news articles. Use for current events, recent company news, "
        "or any fact that may have changed in the past 90 days. "
        "For stable factual questions, check the knowledge context injected at the start first."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "days_back": {"type": "integer"},
        },
        "required": ["query", "days_back"],
    },
}


def run_research_session(user_message: str, user_id: str) -> str:
    session_id = str(uuid.uuid4())

    # Retrieve and inject relevant memories before the session starts
    past_sessions = retrieve_episodic(user_message, user_id)
    knowledge_chunks = retrieve_semantic(user_message)

    memory_context = ""
    if past_sessions:
        memory_context += "\n\n--- PAST SESSIONS (may be outdated; verify with user if uncertain) ---\n"
        memory_context += "\n".join(past_sessions)
    if knowledge_chunks:
        memory_context += "\n\n--- RELEVANT KNOWLEDGE ---\n"
        memory_context += "\n".join(knowledge_chunks)

    system = (
        "You are a financial research assistant. "
        "Help the analyst research companies and markets. "
        + memory_context
    )

    messages = [{"role": "user", "content": user_message}]
    all_messages = list(messages)

    for _ in range(5):
        response = client.messages.create(
            model="claude-sonnet-5-5",
            max_tokens=8192,
            system=system,
            tools=[SEARCH_TOOL],
            thinking={"type": "between_tools"},
            messages=messages,
        )
        if response.stop_reason == "end_turn":
            final_answer = next((b.text for b in response.content if hasattr(b, "text")), "")
            all_messages.append({"role": "assistant", "content": final_answer})
            # Summarize and save the session to episodic memory before returning
            summary = summarize_session(all_messages)
            save_episodic(summary, user_id, session_id)
            return final_answer

        messages.append({"role": "assistant", "content": response.content})
        all_messages.append({"role": "assistant", "content": str(response.content)})
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                articles = tavily.search(
                    query=block.input["query"],
                    max_results=5,
                    days=block.input["days_back"],
                )["results"]
                result_text = json.dumps(articles)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_text,
                })
                all_messages.append({"role": "tool", "content": result_text})
        messages.append({"role": "user", "content": tool_results})

    return "Session exceeded iteration budget."

if __name__ == '__main__':

    result = run_research_session("What are Nvidia's latest earnings?", "pzarros")
    #result = retrieve_episodic('Nvidia earnings.','pzarros')
    print(result)