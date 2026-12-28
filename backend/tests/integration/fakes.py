"""Stand-ins for OpenAI. Everything else in the integration tests is real."""
import hashlib

import numpy as np
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

DIM = 1536


def unit_vector(*weights):
    """A vector built from its first few components, padded with zeros."""
    v = np.zeros(DIM)
    v[: len(weights)] = weights
    return (v / np.linalg.norm(v)).tolist()


class FakeOpenAI:
    def __init__(self):
        self.reset()

    def reset(self):
        self.calls = []        # (kind, prompt text)
        self.vectors = {}      # text -> embedding override
        self.replies = {
            "answer": "A bond is a security deposit.", "evaluator": "0.9",
            "condense": "standalone question", "rewrite": "rewritten query",
            "title": "Bond question", "context": "CTX",
        }

    def count(self, kind):
        return sum(1 for k, _ in self.calls if k == kind)

    # --- embeddings ---
    def embed_query(self, text):
        if text in self.vectors:
            return self.vectors[text]
        seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")
        v = np.random.default_rng(seed).standard_normal(DIM)
        return (v / np.linalg.norm(v)).tolist()

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]

    # --- chat models ---
    def chat_model(self, **_):
        def respond(prompt):
            text = "\n".join(str(m.content) for m in prompt.to_messages())
            markers = {
                "relevance grader": "evaluator", "Latest question:": "condense",
                "Original query:": "rewrite", "summarize what he is discussing": "title",
                "<chunk>": "context",
            }
            kind = next((k for marker, k in markers.items() if marker in text), "answer")
            self.calls.append((kind, text))
            reply = self.replies[kind]
            if isinstance(reply, Exception):
                raise reply
            return AIMessage(content=reply)

        return RunnableLambda(respond)


openai = FakeOpenAI()
