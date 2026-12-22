
from typing import Any, TypedDict

from langgraph.graph import StateGraph, START, END

from backend.core.config import settings
from backend.integrations.llm.embeddings import embed
from backend.rag.vectorstore import search
from backend.observability.tracing import trace
from backend.guardrails.checks import check_input, check_output
from backend.integrations.llm.chat import generate_answer


class State(TypedDict, total=False):
    question: str
    principal: Any 
    passages: list
    answer: str
    sources: list
    status: str
    history: list

# question:	Current user question
# principal: Authenticated user's information
# passages:	Retrieved document chunks
# answer: LLM-generated answer
# sources: References used to generate the answer
# status: Workflow result status
# history: Previous conversation messages
# total=False means all fields are optional



# validates the user's question before processing it.
@trace("guard")
def guard(s):
    return {
        "question": check_input(s["question"])
    }


@trace("retrieve")
def retrieve(s):
    principal = s["principal"]

    # Include the most recent user question for short follow-ups.
    prior_questions = [
        message["content"]
        for message in s.get("history", [])
        if message["role"] == "user"
    ]

    query = (
        prior_questions[-1] + "\nFollow-up: " + s["question"]
        if prior_questions
        else s["question"]
    )

    # Tenant-based filtering removed.
    hits = search(
        embed(query),
        principal.groups,
        principal.subject,
    )

    # Remove results below the configured relevance threshold.
    hits = [
        hit for hit in hits
        if hit["score"] >= settings().min_relevance
    ]

    sources = [
        {
            "index": i + 1,
            "document_id": hit["metadata"].get("document_id", ""),
            "title": hit["metadata"].get("title", ""),
            "page": hit["metadata"].get("page", 1),
            "excerpt": hit["metadata"].get("text", "")[:320],
        }
        for i, hit in enumerate(hits)
    ]

    return {
        "passages": hits,
        "sources": sources,
    }

# decides which node should execute after document retrieval
def route(s):
    return "generate" if s["passages"] else "no_evidence"


@trace("no_evidence")
def no_evidence(s):
    return {
        "answer": (
            "I could not find supporting evidence in documents "
            "you are authorized to access."
        ),
        "status": "no_evidence",
    }


@trace("generate")
def generate(s):
    evidence = "\n\n".join(
        f'[{i + 1}] {hit["metadata"].get("title", "Document")}, '
        f'page {hit["metadata"].get("page", 1)}: '
        f'{hit["metadata"].get("text", "")}'
        for i, hit in enumerate(s["passages"])
    )

    # chunk is stored as text meta data and passed to the LLM

    answer = generate_answer(
        question=s["question"],
        evidence=evidence,
        history=s.get("history", []),
    )

    return {
        "answer": answer,
        "status": "answered",
    }


@trace("validate")
def validate(s):
    return {
        "answer": check_output(s["answer"])
    }


def make_graph():
    graph_builder = StateGraph(State)

    nodes = [
        ("guard", guard),
        ("retrieve", retrieve),
        ("no_evidence", no_evidence),
        ("generate", generate),
        ("validate", validate),
    ]

    for name, function in nodes:
        graph_builder.add_node(name, function)

    graph_builder.add_edge(START, "guard")
    graph_builder.add_edge("guard", "retrieve")

    graph_builder.add_conditional_edges(
        "retrieve",
        route,
        {
            "generate": "generate",
            "no_evidence": "no_evidence",
        },
    )

    graph_builder.add_edge("generate", "validate")
    graph_builder.add_edge("validate", END)
    graph_builder.add_edge("no_evidence", END)

    return graph_builder.compile()


graph = make_graph()


@trace("chat")
def chat(principal, question, history=None):

    result = graph.invoke({
        "principal": principal,
        "question": question,
        "history": history or [],
    })

    return {
        "answer": result["answer"],
        "sources": result.get("sources", []),
        "status": result.get("status", "answered"),
    }
