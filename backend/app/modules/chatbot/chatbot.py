from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser
from sqlalchemy.orm import Session, selectinload
from app.models import Chunk, Role
from app.schema import ChatbotResponse, PastMessage
from sqlalchemy import select
from app.modules.chatbot.tokenbudget import TokenBudget
from typing import TypedDict, Annotated, Optional
from langchain_core.messages import AIMessage, HumanMessage, BaseMessage, RemoveMessage, trim_messages
from langchain_core.messages.utils import count_tokens_approximately
from langgraph.graph.message import add_messages, REMOVE_ALL_MESSAGES
from langgraph.checkpoint.memory import InMemorySaver
from app.core.config import get_settings
from langgraph.graph import StateGraph
from app.modules.chatbot.security import SecurityPipeline
from app.modules.chatbot.cache import CachingLayer
from langgraph.graph import START,END
from langsmith import traceable
from pydantic import SecretStr
from langchain_openai import OpenAIEmbeddings
from langchain_core.runnables import RunnableConfig


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    query: str
    standalone_query: str
    retrieval_query: str
    retries: int
    doc_retries: int
    k: int
    context_docs: list[str]
    model_used: str
    extra_data: dict
    error: Optional[str]
    attempt_failed: bool

class ChatBotAgent:
    def __init__(self):
        ####################
        # Configurations
        ####################
        self.__settings = get_settings()

        ####################
        # Other attributes
        ####################
        self.__max_retries = self.__settings.max_retries
        self.__max_doc_retries = self.__settings.max_doc_retries
        self.__max_primary_model_retries = self.__settings.max_primary_model_retries
        self.__no_answer_message = "I cannot answer this question reliably. The following website may contain useful information (https://www.consumer.vic.gov.au/housing/renting). Otherwise you can try contacting Consumer Affairs Victoria at https://www.consumer.vic.gov.au/contact-us"

        ####################
        # Memory settings
        ####################
        self.__max_history_messages = self.__settings.max_history_messages
        self.__max_history_tokens = self.__settings.max_history_tokens

        ####################
        # Embedder
        ####################
        self.__embedder = OpenAIEmbeddings(model=self.__settings.embedding_model)

        ####################
        # Generators
        ####################
        self.__primary_generator = ChatOpenAI(
            model= self.__settings.primary_model,
            temperature=0,
            timeout=30,
            max_retries=0,
            api_key=SecretStr(self.__settings.openai_api_key)
        )

        self.__fallback_generator = ChatOpenAI(
            model=self.__settings.fallback_model,
            temperature=0,
            timeout=30,
            max_retries=0,
            api_key=SecretStr(self.__settings.openai_api_key)
        )

        ####################
        # Evaluator/Critic
        ####################
        self.__evaluator_model = ChatOpenAI(
            model=self.__settings.evaluator_model,
            temperature=0,
            max_retries=0,
            timeout=30,
            api_key=SecretStr(self.__settings.openai_api_key)
        )

        ####################
        # Query Rewriter
        ####################
        self.__rewriter_model = ChatOpenAI(
            model=self.__settings.rewriter_model,
            temperature=0.3,
            timeout=30,
            api_key=SecretStr(self.__settings.openai_api_key)
        )


        ####################
        # Prompts
        ####################
        self.__generator_prompt = ChatPromptTemplate.from_messages([
            ("system", f"""
                You are a polite and helpful assistant who answers questions based on Victorian renting laws in Australia.

                If the context does not contain sufficient information to answer the question reliably, reply: '{self.__no_answer_message}'.
                
                """),
            MessagesPlaceholder("history"),
            ("user", """
                Use the following context to answer the question.

                Context:
                {context}

                Question:
                {query}
            """)
        ])

        self.__evaluator_prompt = ChatPromptTemplate.from_messages([
            ("system", f"""
                You are a relevance grader. Given a user query and a document, determine if the document contains information relevant to answering the query.

                Ouput ONLY a number between 0 and 1 as using the guideline below:
                - 1.0 = Highly relevant, directly answers the query
                - 0.7 = Somewhat relevant, contains related information
                - 0.3 = Marginally relevant, tangentially related
                - 0.0 = Not relevant at all

                Ouput ONLY the number, NOTHING ELSE!
            """),
            ("human", """
                    Query: {query}
                    Document: {document}
                    Relevance score:
            """)
        ])

        self.__rewriter_prompt = ChatPromptTemplate.from_messages([
            ("system", """
                You are a query rewriter for a RAG Chatbot for the rental laws/rights in Victoria, Australia.
                The original query didn't retrieve relevant documents.

                Rewrite the query to be more specific and likely to match relevant documents.
                Consider:
                - Adding synonyms or related terms
                - Being more specific about what information is needed
            """),
            ("human", """
                Original query: {query}
                Rewritten query:
            """)
        ])

        self.__condense_prompt = ChatPromptTemplate.from_messages([
            ("system", """
                You are a query rewriter for a RAG Chatbot for the rental laws/rights in Victoria, Australia.

                Given the chat history and the latest user question, rewrite the latest question as a standalone question
                that can be understood without the chat history (resolve pronouns and references such as "it", "that", "what about bonds").

                Do NOT answer the question.
                If the question is already standalone, return it unchanged.
                Output ONLY the standalone question, NOTHING ELSE!
            """),
            MessagesPlaceholder("history"),
            ("human", """
                Latest question: {query}
                Standalone question:
            """)
        ])

        ####################
        # Dependencies
        ####################
        self.__budgeter = TokenBudget(self.__settings.max_tokens_per_request)
        self.__security_pipeline = SecurityPipeline()
        self.__cache = CachingLayer()

        ####################
        # Chains
        ####################
        self.__primary_rag_chain = self.__generator_prompt | self.__primary_generator | StrOutputParser()
        self.__fallback_rag_chain = self.__generator_prompt | self.__fallback_generator | StrOutputParser()
        self.__evaluator_chain = self.__evaluator_prompt | self.__evaluator_model | StrOutputParser()
        self.__rewriter_chain = self.__rewriter_prompt | self.__rewriter_model | StrOutputParser()
        self.__condense_chain = self.__condense_prompt | self.__rewriter_model | StrOutputParser()

        ####################
        # Memory (short-term, per thread)
        ####################
        self.__checkpointer = InMemorySaver()

        self.__graph = self.__build_graph().compile(checkpointer=self.__checkpointer)


    def __history_window(self, state: AgentState) -> list[BaseMessage]:
        """Previous conversation turns (excluding the current question) trimmed to the history token budget"""
        previous_messages = state["messages"][:-1]

        if not previous_messages:
            return []

        return trim_messages(
            previous_messages,
            strategy="last",
            max_tokens=self.__max_history_tokens,
            token_counter=count_tokens_approximately,
            start_on="human",
            end_on=("ai",),
            include_system=False
        )


    def __build_graph(self):

        ######################
        # NODES
        ######################
        def prune_history(state: AgentState) -> dict:
            """Cap the size of the stored conversation (previous messages + the new question)"""
            try:
                messages = state["messages"]
                keep = self.__max_history_messages + 1

                if len(messages) <= keep:
                    return {}

                return {
                    "messages": [RemoveMessage(id=str(m.id)) for m in messages[:-keep] if m.id is not None]
                }
            except Exception as e:
                return {
                    "error": str(e)
                }

        def check_budget(state: AgentState) -> dict:
            """Check if query is out of budget"""
            try:
                within_bugdet, token_count = self.__budgeter.check_budget(str(state["query"]))
                extra_data: dict = {
                    "within_budget": within_bugdet
                }

                if not within_bugdet:
                    extra_data["failure_message"] = "The query is too long. Please shorten the query."

                return {
                    "extra_data": extra_data
                }
            except Exception as e:
                return {
                    "error": str(e)
                }


        def input_security_check(state: AgentState) -> dict:
            """Check if query is safe to process"""
            try:
                safe, cleaned, warnings = self.__security_pipeline.check_input(str(state["query"]))

                extra_data: dict = {
                    **state["extra_data"],
                    "safe": safe,
                    "warnings": warnings
                }

                if not safe:
                    extra_data["failure_message"] = "Unsafe content has been detected in the query. Kindly check the query and remove them."

                return {
                    "messages": [HumanMessage(content=cleaned, id=state["messages"][-1].id)],
                    "query": cleaned,
                    "extra_data": extra_data
                }

            except Exception as e:
                return {
                    "error": str(e)
                }

        def condense_query(state: AgentState) -> dict:
            """Turn the latest question into a standalone question using the conversation history"""
            try:
                query = str(state["query"])
                history = self.__history_window(state)

                # First turn (or no usable history): no need for an LLM call
                if not history:
                    return {
                        "standalone_query": query,
                        "retrieval_query": query
                    }

                result = self.__condense_chain.invoke({"history": history, "query": query}).strip()
                standalone_query = result or query

                return {
                    "standalone_query": standalone_query,
                    "retrieval_query": standalone_query
                }

            except Exception as e:
                return {
                    "error": str(e)
                }

        def check_cache(state: AgentState) -> dict:
            """Check if a response for the query has been cached"""
            try:
                cached_entry = self.__cache.get(str(state["standalone_query"]))

                if cached_entry:
                    cached_response, cached_sources = cached_entry
                    return {
                        "messages": [AIMessage(content=cached_response)],
                        "model_used": "cache",
                        "extra_data": {**state["extra_data"], "in_cache": True, "sources": cached_sources}
                    }

                return {
                    "extra_data": {**state["extra_data"], "in_cache": False}
                }

            except Exception as e:
                return {
                    "error": str(e)
                }


        def get_context(state: AgentState, config: RunnableConfig) -> dict:
            try:
                query = str(state["retrieval_query"])
                search_vector = self.__embedder.embed_query(query)
                context_docs: list[str] = list()
                sources:list[str] = list()
                configurable = config.get("configurable") or  {}
                db: Session | None = configurable.get("db")

                if db is None:
                    raise ValueError("A database session must be passed via config['configurable']['db']")

                stmt = (
                    select(Chunk)
                    .options(selectinload(Chunk.document))
                    .order_by(Chunk.embedding.cosine_distance(search_vector))
                    .limit(state["k"])
                )

                top_k_chunks = db.scalars(stmt).all()

                for chunk in top_k_chunks:
                    context_docs.append(str(chunk.content))
                    sources.append(chunk.document.url)

                return {
                    "context_docs": context_docs,
                    "extra_data": {
                        **state["extra_data"],
                        "sources": list(sources)
                    }
                }

            except Exception as e:
                return {
                    "error": str(e)
                }

        def evaluate_context_documents(state: AgentState) -> dict:
            try:
                query = str(state["standalone_query"])
                context_docs = state["context_docs"]
                sources = state["extra_data"]["sources"]

                inputs = [{"query": query, "document":doc} for doc in context_docs]

                results = self.__evaluator_chain.batch(
                    inputs,
                    config={"max_concurrency": 4},
                    return_exceptions=True
                )

                scores = []
                relevant_docs = []
                relevant_sources = []

                for doc, result, source in zip(context_docs, results, sources):
                    if isinstance(result, Exception):
                        score = 0.0
                    else:
                        try:
                            score = float(result.strip())
                        except ValueError:
                            score = 0.0
                    scores.append(score)
                    if score >= 0.7:
                        relevant_docs.append(doc)
                        relevant_sources.append(source)

                return {
                    "context_docs": relevant_docs,
                    "extra_data": {
                        **state["extra_data"],
                        "sources": relevant_sources,
                        "scores": scores
                    }
                }
            
            except Exception as e:
                return {
                    "error": str(e)
                }

        def rewrite_query(state: AgentState) -> dict:
            try:
                query = str(state["standalone_query"])
                doc_retries = state.get("doc_retries", 0)

                result = self.__rewriter_chain.invoke({"query": query}).strip()

                return {
                    "retrieval_query": result,
                    "doc_retries": doc_retries + 1,
                }

            except Exception as e:
                return {
                    "error": str(e)
                }

        def use_primary_model(state: AgentState) -> dict:
            try:
                query = state["retrieval_query"]
                context = "\n\n".join(state["context_docs"])
                history = self.__history_window(state)

                model_response = self.__primary_rag_chain.invoke({"history": history, "context": context, "query": query})

                return {
                    "messages": [AIMessage(content=model_response)],
                    "attempt_failed": False,
                    "model_used": self.__settings.primary_model
                }

            except Exception as e:

                retries = state["retries"] + 1

                if retries < self.__max_retries:
                    return {
                        "retries": retries,
                        "attempt_failed": True
                    }
                else:
                    return {
                        "retries": retries,
                        "attempt_failed": True,
                        "error": str(e)
                    }

        def use_fallback_model(state: AgentState) -> dict:
            try:
                query = state["retrieval_query"]
                context = "\n\n".join(state["context_docs"])
                history = self.__history_window(state)

                model_response = self.__fallback_rag_chain.invoke({"history": history, "context": context, "query": query})

                return {
                    "messages": [AIMessage(content=model_response)],
                    "attempt_failed": False,
                    "model_used": self.__settings.fallback_model
                }

            except Exception as e:

                retries = state["retries"] + 1

                if retries < self.__max_retries:
                    return {
                        "retries": retries,
                        "attempt_failed": True
                    }
                else:
                    return {
                        "retries": retries,
                        "attempt_failed": True,
                        "error": str(e)
                    }

        def validate_output(state: AgentState) -> dict:
            try:
                last = state["messages"][-1]
                validated_output, warnings = self.__security_pipeline.check_output(str(last.content))

                try:
                    if not warnings:
                        self.__cache.set(
                            str(state["standalone_query"]),
                            validated_output,
                            state["extra_data"].get("sources") or [""],
                        )
                except Exception as e:
                    warnings.append(str(e))

                return {
                    "messages": [AIMessage(content=validated_output, id=last.id)],
                    "extra_data": {
                        **state["extra_data"],
                        "warnings": state["extra_data"]["warnings"] + warnings
                    }
                }
            except Exception as e:
                return {"error": str(e)}


        def handle_error(state: AgentState) -> dict:
            """Handle errors"""
            return {
                "messages": [
                    AIMessage(content= (
                        "I'm sorry. I'm having trouble processing your request right now. Please try again in a moment."
                    ))
                ],
                "model_used": "error_handler",
                "extra_data": {
                    **state["extra_data"],
                    "sources": [""]
                }
            }

        def handle_failures(state: AgentState) -> dict:
            """Handle early non-error exits by the agent"""
            try: 
                return {
                    "messages": [
                        AIMessage(content= state["extra_data"].get("failure_message") or self.__no_answer_message)
                    ],
                    "model_used": "",
                    "extra_data": {
                        **state["extra_data"],
                        "sources": [""]
                    }
                }
            except Exception as e:
                return {
                    "error": str(e)
                }


        #######################
        # DECISION BOXES
        #######################
        def route_after_prune_history(state: AgentState) -> str:
            try:
                if state.get("error"):
                    return "error"

                return "check_budget"
            except:
                return "error"

        def route_after_check_budget(state:AgentState) -> str:
            try: 
                if state.get("error") is None:
                    if state["extra_data"]["within_budget"]:
                        return "within_budget"
                    return "out_of_budget"
                return "error"
            except Exception:
                return "error"

        def route_after_input_security_check(state: AgentState) -> str:
            try:
                if state.get("error") is None:
                    if state["extra_data"]["safe"]:
                        return "safe"
                    return "not_safe"
                return "error"
            except Exception:
                return "error"

        def route_after_condense_query(state: AgentState) -> str:
            try:
                if state.get("error"):
                    return "error"

                return "success"
            except:
                return "error"

        def route_after_check_cache(state: AgentState) -> str:
            try:
                if state.get("error") is None:
                    if state["extra_data"]["in_cache"]:
                        return "in_cache"
                    return "not_in_cache"
                return "error"
            except Exception:
                return "error"

        def route_after_get_context(state: AgentState) -> str:
            try:
                if state.get("error"):
                    return "error"

                return "success"
            except:
                return "error"

        def route_after_evaluate_context_documents(state: AgentState) -> str:
            try:
                if state.get("error"):
                    return "error"
                
                context_docs = state.get("context_docs")

                if len(context_docs) > 0:
                    return "generate"
                elif state.get("doc_retries", self.__max_doc_retries) < self.__max_doc_retries:
                    return "rewrite"
                else:
                    return "no_context"

            except:
                return "error"

        def route_after_rewrite_query(state: AgentState) -> str:
            try:
                if state.get("error"):
                    return "error"

                return "success"
            except:
                return "error"

        def route_after_use_model(state:AgentState) -> str:
            try:
                if state.get("error"):
                    return "error"

                if not state.get("attempt_failed"):
                    return "success"
                elif state["retries"] < self.__max_primary_model_retries:
                    return "retry_primary"
                elif state["retries"] < self.__max_retries:
                    return "fallback"

                return "error"
            except:
                return "error"

        def route_after_validate_output(state:AgentState) -> str:
            try:
                if state.get("error"):
                    return "error"

                return "validated"
            except:
                return "error"
        

        def route_after_failure(state:AgentState) -> str:
            try:
                if state.get("error") is None:
                    return "No error"
                else:
                    return "error"
            except:
                return "error"

        # Graph initialization
        graph = StateGraph(AgentState)

        # Nodes
        graph.add_node("prune_history", prune_history)
        graph.add_node("check_budget", check_budget)
        graph.add_node("input_security_check", input_security_check)
        graph.add_node("condense_query", condense_query)
        graph.add_node("check_cache", check_cache)
        graph.add_node("get_context", get_context)
        graph.add_node("evaluate_context_documents", evaluate_context_documents)
        graph.add_node("rewrite_query", rewrite_query)
        graph.add_node("use_primary_model", use_primary_model)
        graph.add_node("use_fallback_model", use_fallback_model)
        graph.add_node("validate_output", validate_output)
        graph.add_node("handle_failures", handle_failures)
        graph.add_node("handle_error", handle_error)

        # Edges
        graph.add_edge(start_key=START,end_key="prune_history")
        graph.add_edge(start_key="handle_error", end_key=END)

        # Decision boxes
        graph.add_conditional_edges(
            "prune_history",
            route_after_prune_history,
            {"error": "handle_error", "check_budget": "check_budget"}
        )


        graph.add_conditional_edges(
            "check_budget",
            route_after_check_budget,
            {"within_budget": "input_security_check", "out_of_budget": "handle_failures", "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "input_security_check",
            route_after_input_security_check,
            {"safe": "condense_query", "not_safe": "handle_failures", "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "condense_query",
            route_after_condense_query,
            {"success": "check_cache", "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "check_cache",
            route_after_check_cache,
            {"in_cache": END, "not_in_cache": "get_context", "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "get_context",
            route_after_get_context,
            {"error": "handle_error", "success": "evaluate_context_documents"}
        )

        graph.add_conditional_edges(
            "evaluate_context_documents",
            route_after_evaluate_context_documents,
            {"error": "handle_error", "generate": "use_primary_model", "rewrite": "rewrite_query", "no_context": "handle_failures" }
        )

        graph.add_conditional_edges(
            "rewrite_query",
            route_after_rewrite_query,
            {"error": "handle_error", "success": "get_context"}
        )

        graph.add_conditional_edges(
            "use_primary_model",
            route_after_use_model,
            {"success": "validate_output", "error": "handle_error", "retry_primary": "use_primary_model", "fallback": "use_fallback_model"}
        )

        graph.add_conditional_edges(
            "use_fallback_model",
            route_after_use_model,
            {"success": "validate_output", "error": "handle_error", "fallback": "use_fallback_model", "retry_primary": "handle_error"}
        )

        graph.add_conditional_edges(
            "validate_output",
            route_after_validate_output,
            {"validated": END, "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "handle_failures",
            route_after_failure,
            {"No error": END, "error":"handle_error"}
        )

        return graph

    @traceable(name="ChatBotAgent", process_inputs=lambda inputs: {"query": inputs.get("query")})
    def invoke(self, query: str, db:Session, thread_id: str) -> ChatbotResponse:
        # Every per-turn field is reset on each call, because the checkpointer
        # restores the previous turn's state for the same thread_id.
        result = self.__graph.invoke(input = {
            "messages": [HumanMessage(content=query)],
            "query": query,
            "standalone_query": "",
            "retrieval_query": "",
            "retries": 0,
            "doc_retries": 0,
            "k":4,
            "context_docs": list(),
            "model_used": "",
            "extra_data": dict(),
            "error": None,
            "attempt_failed": False
        },
        config={
            "configurable":{
                "db":db,
                "thread_id": thread_id
            }
        })

        sources = set("")

        if not(str(result["messages"][-1].content) == self.__no_answer_message or ("sources" not in result["extra_data"])):
            sources=set(result["extra_data"]["sources"])


        return ChatbotResponse(
            response=str(result["messages"][-1].content),
            sources=sources,
            model_used=result.get("model_used"),
            error=result.get("error"),
            warnings= result["extra_data"]["warnings"] if "warnings" in result["extra_data"] else None,
            conversation_id=thread_id
        )

    def load_past_conversation(self, conversation_id: str, past_messages: list[PastMessage]):
        past_conversation = list()
        for past_message in past_messages:
            if past_message.role == Role.HUMAN:
                past_conversation.append(HumanMessage(content=past_message.content))
            elif past_message.role == Role.AI:
                past_conversation.append(AIMessage(content=past_message.content))

        if not past_conversation:
            return

        self.__graph.update_state(
            config={"configurable": {
                "thread_id": conversation_id
            }},
            values={"messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), *past_conversation]},
            as_node="validate_output"
        )

    def delete_conversation_memory(self, conversation_id: str) -> None:
        """Remove all checkpoints held for this conversation."""
        self.__checkpointer.delete_thread(conversation_id)

    def get_cache_stats(self):
        return self.__cache.stats