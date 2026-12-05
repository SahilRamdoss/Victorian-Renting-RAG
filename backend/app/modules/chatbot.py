from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from sqlalchemy.orm import Session, selectinload
from app.models import Chunk
from app.schema import ChatbotResponse
from sqlalchemy import select
from app.modules.tokenbudget import TokenBudget
from typing import TypedDict, Annotated, Optional
from langchain_core.messages import AIMessage, HumanMessage, BaseMessage
from langgraph.graph.message import add_messages
from app.core.config import get_settings
from langgraph.graph import StateGraph
from app.modules.security import SecurityPipeline
from app.modules.cache import CachingLayer
from langgraph.graph import START,END
from langsmith import traceable
from pydantic import SecretStr
from langchain_openai import OpenAIEmbeddings
from langchain_core.runnables import RunnableConfig


# output_tokens = self.__budgeter.get_token_count(model_reponse)
# self.__budgeter.record_usage(token_count, output_tokens)


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    retries: int 
    k: int
    model_used: str
    extra_data: dict
    error: Optional[str]
    attempt_failed: bool

class ChatBotAgent:
    def __init__(self):
        # Configurations
        self.__settings = get_settings()
        self.__embedder = OpenAIEmbeddings(model=self.__settings.embedding_model)

        self.__primary_llm = ChatOpenAI(
            model= self.__settings.primary_model,
            temperature=0,
            timeout=30,
            max_retries=0,
            api_key=SecretStr(self.__settings.openai_api_key)
        )

        self.__fallback_llm = ChatOpenAI(
            model=self.__settings.fallback_model,
            temperature=0,
            timeout=30,
            max_retries=0,
            api_key=SecretStr(self.__settings.openai_api_key)
        )

        # Dependencies
        self.__budgeter = TokenBudget(5000)
        self.__security_pipeline = SecurityPipeline()
        self.__cache = CachingLayer()

        # Other attributes
        self.__max_retries = self.__settings.max_retries
        self.__max_primary_model_retries = self.__settings.max_primary_model_retries
        self.__no_answer_message = "I cannot answer this question reliably. The following website may contain useful information (https://www.consumer.vic.gov.au/housing/renting). Otherwise you can try contacting Consumer Affairs Victoria at https://www.consumer.vic.gov.au/contact-us"

        self.__prompt = ChatPromptTemplate.from_messages([
            ("system", f"""
                You are a polite and helpful assistant who answers questions based on Victorian renting laws in Australia.

                If the context does not contain sufficient information to answer the question reliably, reply: '{self.__no_answer_message}'.
                
                """),
            ("user", """
                Use the following context to answer the question.

                Context:
                {context}

                Question:
                {query}
            """)
        ])

        self.__primary_rag_chain = self.__prompt | self.__primary_llm | StrOutputParser()
        self.__fallback_rag_chain = self.__prompt | self.__fallback_llm | StrOutputParser()

        self.__graph = self.__build_graph().compile()


    def __build_graph(self):

        ######################
        # NODES
        ######################
        def check_budget(state: AgentState) -> dict:
            """Check if query is out of budget"""
            try:
                within_bugdet, token_count = self.__budgeter.check_budget(str(state["messages"][0].content))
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
                safe, cleaned, warnings = self.__security_pipeline.check_input(str(state["messages"][0].content))

                extra_data: dict = {
                    **state["extra_data"],
                    "safe": safe,
                    "warnings": warnings
                }

                if not safe:
                    extra_data["failure_message"] = "Unsafe content has been detected in the query. Kindly check the query and remove them."

                return {
                    "messages": [HumanMessage(content=cleaned, id=state["messages"][0].id)],
                    "extra_data": extra_data
                }

            except Exception as e:
                return {
                    "error": str(e)
                }

        def check_cache(state: AgentState) -> dict:
            """Check if a response for the query has been cached"""
            try:
                cached_entry = self.__cache.get(str(state["messages"][0].content))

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
                query = str(state["messages"][0].content)
                search_vector = self.__embedder.embed_query(query)
                context = ""
                sources:set[str] = set()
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
                    context = context + chunk.content + " "
                    sources.add(chunk.document.url)

                return {
                    "extra_data": {
                        **state["extra_data"],
                        "context": context,
                        "sources": list(sources)
                    }
                }

            except Exception as e:
                return {
                    "error": str(e)
                }

        def use_primary_model(state: AgentState) -> dict:
            try:
                query = state["messages"][0].content
                context = state["extra_data"]["context"]

                model_response = self.__primary_rag_chain.invoke({"context": context, "query": query})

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
                query = state["messages"][0].content
                context = state["extra_data"]["context"]

                model_response = self.__fallback_rag_chain.invoke({"context": context, "query": query})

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
                            str(state["messages"][0].content),
                            validated_output,
                            state["extra_data"].get("sources") or [""],
                        )
                except Exception as e:
                    warnings.append(str(e))

                state["extra_data"]["warnings"].extend(warnings)

                return {
                    "messages": [AIMessage(content=validated_output, id=last.id)],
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
                    "sources": [""]
                }
            }

        def handle_failures(state: AgentState) -> dict:
            """Handle early non-error exits by the agent"""
            try: 
                return {
                    "messages": [
                        AIMessage(content= state["extra_data"]["failure_message"])
                    ],
                    "model_used": "",
                    "extra_data": {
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

        def route_after_use_model(state:AgentState) -> str:
            try:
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
        graph.add_node("check_budget", check_budget)
        graph.add_node("input_security_check", input_security_check)
        graph.add_node("check_cache", check_cache)
        graph.add_node("get_context", get_context)
        graph.add_node("use_primary_model", use_primary_model)
        graph.add_node("use_fallback_model", use_fallback_model)
        graph.add_node("validate_output", validate_output)
        graph.add_node("handle_failures", handle_failures)
        graph.add_node("handle_error", handle_error)

        # Edges
        graph.add_edge(start_key=START,end_key="check_budget")
        graph.add_edge(start_key="handle_error", end_key=END)

        # Decision boxes
        graph.add_conditional_edges(
            "check_budget",
            route_after_check_budget,
            {"within_budget": "input_security_check", "out_of_budget": "handle_failures", "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "input_security_check",
            route_after_input_security_check,
            {"safe": "check_cache", "not_safe": "handle_failures", "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "check_cache",
            route_after_check_cache,
            {"in_cache": END, "not_in_cache": "get_context", "error": "handle_error"}
        )

        graph.add_conditional_edges(
            "get_context",
            route_after_get_context,
            {"error": "handle_error", "success": "use_primary_model"}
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
    def invoke(self, query: str, db:Session) -> ChatbotResponse:
        result = self.__graph.invoke(input = {
            "messages": [HumanMessage(content=query)],
            "retries": 0,
            "k":4,
            "model_used": "",
            "extra_data": dict(),
            "error": None,
            "attempt_failed": False
        },
        config={
            "configurable":{
                "db":db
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
            warnings= result["extra_data"]["warnings"] if "warnings" in result["extra_data"] else None
        )

    def get_cache_stats(self):
        return self.__cache.stats