"""Graph smoke tests using a fake model and mock database writes."""
import unittest
from unittest.mock import patch
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from graph import build_graph
from tools import list_saved_offers

class GraphTests(unittest.TestCase):
    def test_hidden_user_id(self):
        properties = list_saved_offers.tool_call_schema.model_json_schema()["properties"]
        self.assertNotIn("user_id",properties)

    def test_pauses_before_writing(self):
        def fake_agent(state):
            return {"messages":[AIMessage(content="",tool_calls=[{
                "name":"propose_offer","id":"offer-test","args":{"supplier":"Demo",
                "product":"Chair","unit_price":200,"currency":"EGP","source":"User-provided quote"}}])]}
        for approved in (True,False):
            g=build_graph(InMemorySaver(),fake_agent)
            config={"configurable":{"thread_id":str(approved)}}
            with patch("db.apply_decision",return_value="Decision recorded") as write:
                result=g.invoke({"messages":[("user","Save offer")],"user_id":"test","search_results":[]},config)
                self.assertTrue(result.get("__interrupt__"))
                write.assert_not_called()
                result=g.invoke(Command(resume={"approved":approved}),config)
                self.assertEqual(write.call_count,1)
                self.assertIs(write.call_args.args[-1],approved)
                self.assertEqual(result["messages"][-1].content,"Decision recorded")

if __name__=="__main__":
    unittest.main()
