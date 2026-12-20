"""Test session memory without an actual Gemini API call."""
import unittest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from graph import build_graph

class MemoryTests(unittest.TestCase):
    def test_memory_is_scoped_by_thread(self):
        def fake_agent(state):
            seen = [m.content for m in state["messages"] if m.type == "human"]
            return {"messages":[AIMessage(content=" | ".join(seen))]}
        graph=build_graph(MemorySaver(),fake_agent)
        first={"configurable":{"thread_id":"first"}}
        second={"configurable":{"thread_id":"second"}}
        def ask(text,config):
            return graph.invoke({"messages":[("user",text)],"user_id":"mai","search_results":[],
                                 "database_enabled":False},config)["messages"][-1].content
        self.assertEqual(ask("My budget is 5000 EGP",first),"My budget is 5000 EGP")
        self.assertEqual(ask("What is my budget?",first),"My budget is 5000 EGP | What is my budget?")
        self.assertEqual(ask("What is my budget?",second),"What is my budget?")

if __name__=="__main__":
    unittest.main()
