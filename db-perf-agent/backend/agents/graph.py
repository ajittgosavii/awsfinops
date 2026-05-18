from langgraph.graph import StateGraph, END
from agents.state import TriageState
from agents.parser_node import parser_node
from agents.classifier_node import classifier_node
from agents.runbook_node import runbook_node

_graph = None


def get_graph():
    global _graph
    if _graph is None:
        g = StateGraph(TriageState)
        g.add_node("parser", parser_node)
        g.add_node("classifier", classifier_node)
        g.add_node("runbook", runbook_node)
        g.set_entry_point("parser")
        g.add_edge("parser", "classifier")
        g.add_edge("classifier", "runbook")
        g.add_edge("runbook", END)
        _graph = g.compile()
    return _graph
