"""Local interactive chat: python cli.py."""
import json
import os
from uuid import uuid4
from langgraph.types import Command
from graph import get_graph
from config import get_llm
from util import extract_text
import db

def main():
    user_id = os.getenv("PROCUREMENT_USER", "mai")
    print("ProcureDesk — procurement chat")
    print("Type a question in Arabic or English. Type /new to clear the chat, or /exit to quit.")
    try:
        get_llm()
    except Exception as exc:
        print("Gemini configuration failed:", type(exc).__name__, "Check GOOGLE_API_KEY and GEMINI_MODEL in .env.")
        return
    try:
        db.initialize()
        db.ensure_user(user_id)
        database_enabled = True
        print("PostgreSQL: connected locally.")
    except (db.DatabaseUnavailable, ValueError) as exc:
        database_enabled = False
        print("PostgreSQL is not connected:", exc)
        print("Chat-only mode: database read/write features are disabled. Fix .env and restart to reconnect.")
    graph = get_graph()
    def new_config():
        return {"configurable":{"thread_id":str(uuid4())},"recursion_limit":25}
    config = new_config()
    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break
        if not user_input:
            continue
        if user_input.lower() in {"/exit","exit","quit"}:
            break
        if user_input.lower() == "/new":
            config = new_config()
            print("New chat started. Conversation memory cleared; saved PostgreSQL data is unchanged.")
            continue
        payload = {"messages":[("user",user_input)],"user_id":user_id,"search_results":[],
                   "database_enabled":database_enabled}
        try:
            result = graph.invoke(payload,config=config)
            while result.get("__interrupt__"):
                details = result["__interrupt__"][0].value
                print("\nApproval required:")
                print(json.dumps(details,ensure_ascii=False,indent=2))
                answer = input("Approve? [y/N]: ").strip().lower()
                result = graph.invoke(Command(resume={"approved":answer in {"y","yes"}}),config=config)
            print("\nBot:",extract_text(result["messages"][-1].content))
        except (KeyboardInterrupt, EOFError):
            print("\nBye!")
            break
        except Exception as exc:
            print("\nError:",type(exc).__name__)
            print("Check the Gemini API key/model, internet connection and the terminal error. Starting a fresh chat.")
            # Do not leave a half-finished tool invocation in the next conversation.
            config = new_config()

if __name__ == "__main__":
    main()
