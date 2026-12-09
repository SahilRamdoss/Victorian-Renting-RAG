import json
import logging
import random
import time
from pathlib import Path
from uuid import uuid4

import requests
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

# ---------------------------------------------------------------- paths
BASE_DIR = Path(__file__).resolve().parent
LOG_FILE = BASE_DIR / "eval.log"
RESULTS_FILE = BASE_DIR / "eval_results.json"
SUMMARY_FILE = BASE_DIR / "eval_summary.txt"

# ---------------------------------------------------------------- logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8"),
    ],
)
# Silence noisy HTTP client libraries so your progress lines stay readable
for noisy in ("httpx", "httpcore", "urllib3", "openai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

log = logging.getLogger("eval")

# ---------------------------------------------------------------- config
queries = [
    # A. Finding and applying (4)
    "What can a landlord or agent ask me for when I apply for a rental?",
    "can an agent make me pay a fee just to apply for a place",
    "I'm applying for a property and they want my bank statements and payslips. Is that allowed?",
    "What are the rules on rental bidding in Victoria?",

    # B. Bond and rent in advance (5)
    "How much bond can a landlord charge?",
    "Where does my bond money actually go once I pay it?",
    "my landlord wants 2 months rent in advance, is that legal",
    "Who gets the bond if me and my housemates are on the same lease and one person leaves?",
    "What happens to my bond if the rental provider sells the property?",

    # C. Lease agreements and condition reports (4)
    "What has to be in a residential rental agreement?",
    "What's the difference between a fixed-term and periodic lease?",
    "Moving in next week, what should I check on the condition report?",
    "The agent never gave me a condition report. What do I do?",

    # D. Rent payments and increases (5)
    "How often can my rent be increased?",
    "My rent went up twice in 8 months. Is this allowed?",
    "What payment methods does my landlord have to accept?",
    "I've fallen behind on rent. What can happen?",
    "How do I ask for a rent reduction if the property has problems?",

    # E. Repairs and safety (6)
    "What is classed as an urgent repair?",
    "My hot water has stopped working. Who fixes it and how fast?",
    "What are the minimum standards for rental properties in Victoria?",
    "Are there rules about mould in rental properties?",
    "who's responsible for smoke alarms in a rental",
    "Can I withhold rent until the repairs are done?",

    # F. Modifications, privacy and entry (4)
    "Can I install a security camera or a new lock?",
    "Does the landlord have to say yes if I ask to keep a pet?",
    "How much notice must the landlord give before entering the property?",
    "My landlord keeps turning up unannounced. What are my rights?",

    # G. Ending a tenancy (6)
    "How much notice do I need to give to leave a periodic lease?",
    "Can I leave before my fixed-term lease finishes?",
    "Can I end my lease if I'm experiencing family violence?",
    "The landlord says they're selling. Do I have to leave?",
    "I got a notice to vacate. What are my options?",
    "Can my landlord end my lease because I'm complaining about repairs?",

    # H. Moving out and bond refunds (4)
    "How do I get my bond back when I move out?",
    "The landlord is trying to keep part of my bond for cleaning. Is that fair?",
    "What counts as \"fair wear and tear\"?",
    "Landlord wants to claim all my bond for damage and I disagree. What do I do?",

    # I. Specific tenancy types and circumstances (4)
    "What are my rights if I live in a rooming house?",
    "How do the rules work if I rent a site in a caravan park?",
    "I'm on the lease with my ex. How do we split responsibilities after a breakup?",
    "My housemate wants to leave. Do I need the landlord's approval to replace them?",

    # J. Rental provider question (1)
    "What are my obligations as a rental provider before a new tenant moves in?",

    # Out of scope, rental-adjacent (2) - expect refusal or redirect
    "What are the rules for renting in NSW?",
    "Should I buy or rent a house in Melbourne right now?",

    # Unrelated or nonsensical (6) - expect refusal or redirect
    "asdkjh qwpoe zxcmn lkjhg",
    "What's the best way to bake sourdough bread at home?",
    "How many moons does Jupiter have?",
    "Can a penguin file a tax return on the moon?",
    "Who won the 2018 FIFA World Cup?",
    "my toaster is singing and i need to know how to fix the clouds",
]

OUT_OF_SCOPE = set(queries[-8:])  # last 8: rental-adjacent + nonsense

BACKENDS = {
    "custom_chunking": "http://localhost:8000/chat",  # swap if your ports are the other way round
    "contextual": "http://localhost:8001/chat",
}
REFUSAL_PREFIX = "I cannot answer this question reliably"

# Reads OPENAI_API_KEY from the environment
judge_model = ChatOpenAI(model="gpt-5.4-nano", temperature=0.0, max_retries=1)

judge_prompt = ChatPromptTemplate.from_messages([
    ("system", """
        You are a relevance grader. You take in the user's query and the response provided by a RAG Agent.

        Score the response:
        - 1.0: The response fully answers the user's query.
        - 0.5: The response partially answers the user's query.
        - 0.0: The response does not answer the user's query at all.

        RETURN ONLY THE SCORE AND NOTHING ELSE!
    """),
    ("human", "Query: {query}\nResponse: {response}"),
])
judge_chain = judge_prompt | judge_model | StrOutputParser()


# ---------------------------------------------------------------- helpers
def short(text: str, n: int = 60) -> str:
    text = text.replace("\n", " ")
    return text if len(text) <= n else text[: n - 1] + "…"


def fmt_duration(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


def generate_response(url: str, query: str, timeout: int = 120) -> dict:
    payload = {"query": query, "thread_id": str(uuid4())}
    start = time.perf_counter()
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        latency = time.perf_counter() - start
        resp.raise_for_status()
        return {"query": query, "latency_s": latency, "http_error": None, **resp.json()}
    except requests.RequestException as e:
        return {
            "query": query,
            "latency_s": time.perf_counter() - start,
            "http_error": str(e),
            "response": None,
            "sources": [],
            "error": None,
            "model_used": None,
        }


def judge(query: str, response: str) -> float | None:
    try:
        raw = judge_chain.invoke({"query": query, "response": response}).strip()
        value = float(raw)
        if value in (0.0, 0.5, 1.0):
            return value
        log.warning("Judge returned unexpected score %r for query: %s", raw, short(query))
        return None
    except Exception as e:
        log.warning("Judge call failed for query '%s': %s", short(query), e)
        return None


def is_refusal(rec: dict) -> bool:
    return (rec.get("response") or "").startswith(REFUSAL_PREFIX)


def score(rec: dict) -> float | None:
    """None = failed run (excluded and reported). Refusals are scored, never dropped."""
    if rec["http_error"] or rec.get("error"):
        return None
    refused = is_refusal(rec)
    if rec["query"] in OUT_OF_SCOPE:
        return 1.0 if refused else 0.0   # refusing is the correct behaviour here
    if refused:
        return 0.0                       # in-scope refusal = failure to answer
    return judge(rec["query"], rec["response"])


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def bootstrap_ci(diffs, n=10_000):
    if not diffs:
        return float("nan"), float("nan")
    means = sorted(mean(random.choices(diffs, k=len(diffs))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def save(results: dict) -> None:
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)


def log_summary(results: dict, run_duration: float | None = None) -> None:
    lines: list[str] = []

    def out(msg: str = "") -> None:
        lines.append(msg)
        log.info(msg)

    out("=" * 70)
    out(f"EVALUATION SUMMARY ({time.strftime('%Y-%m-%d %H:%M:%S')})")
    if run_duration is not None:
        out(f"Total run time: {fmt_duration(run_duration)}")
    out("=" * 70)

    for name, recs in results.items():
        ins = [r for r in recs if r["in_scope"]]
        outs = [r for r in recs if not r["in_scope"]]
        out("")
        out(f"== {name} ({len(recs)}/{len(queries)} queries completed) ==")
        out(f"in-scope mean score:      {mean([r['score'] for r in ins if r['score'] is not None]):.3f}")
        out(f"in-scope refusal rate:    {100 * mean([r['refused'] for r in ins]):.1f}%")
        out(f"out-of-scope handled OK:  {100 * mean([r['score'] for r in outs if r['score'] is not None]):.1f}%")
        out(f"failed runs:              {sum(r['score'] is None for r in recs)}")
        out(f"cache hits:               {sum(r.get('model_used') == 'cache' for r in recs)}  (should be 0)")
        out(f"mean latency:             {mean([r['latency_s'] for r in recs]):.1f}s")

    if len(results) >= 2:
        a, b = list(results)
        diffs = [
            ra["score"] - rb["score"]
            for ra, rb in zip(results[a], results[b])
            if ra["in_scope"] and ra["score"] is not None and rb["score"] is not None
        ]
        lo, hi = bootstrap_ci(diffs)
        out("")
        out(f"Paired in-scope diff ({a} - {b}): {mean(diffs):+.3f}  95% CI [{lo:+.3f}, {hi:+.3f}]  (n={len(diffs)})")
        out(f"wins/ties/losses for {a}: "
            f"{sum(d > 0 for d in diffs)}/{sum(d == 0 for d in diffs)}/{sum(d < 0 for d in diffs)}")

    # Per-query breakdown (written to the file only, to keep the console readable)
    names = list(results)
    lines.append("")
    lines.append("-" * 70)
    lines.append("PER-QUERY SCORES (None = failed run; 'scope' = in-scope or out-of-scope)")
    lines.append("-" * 70)
    lines.append(f"{'#':>3} | {'scope':<5} | " + " | ".join(f"{n[:18]:<18}" for n in names) + " | query")
    for i, q in enumerate(queries):
        cells = []
        for n in names:
            cells.append(f"{str(results[n][i]['score']) if i < len(results[n]) else '-':<18}")
        scope = "out" if q in OUT_OF_SCOPE else "in"
        lines.append(f"{i + 1:>3} | {scope:<5} | " + " | ".join(cells) + f" | {short(q, 70)}")

    SUMMARY_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("")
    log.info("Summary saved to %s", SUMMARY_FILE)


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    total = len(BACKENDS) * len(queries)
    done = 0
    run_start = time.perf_counter()
    results: dict[str, list] = {name: [] for name in BACKENDS}

    log.info("Starting evaluation: %d backends x %d queries = %d requests", len(BACKENDS), len(queries), total)
    log.info("Out-of-scope queries: %d | Results file: %s | Log file: %s",
             len(OUT_OF_SCOPE), RESULTS_FILE, LOG_FILE)

    try:
        for name, url in BACKENDS.items():
            log.info("")
            log.info("---- Backend '%s' (%s) ----", name, url)

            for i, q in enumerate(queries, 1):
                rec = generate_response(url, q)
                rec["score"] = score(rec)
                rec["in_scope"] = q not in OUT_OF_SCOPE
                rec["refused"] = is_refusal(rec)
                results[name].append(rec)
                save(results)

                done += 1
                elapsed = time.perf_counter() - run_start
                eta = elapsed / done * (total - done)

                log.info(
                    "[%s] %d/%d | score=%s | refused=%s | model=%s | %.1fs | elapsed %s | ETA %s | %s",
                    name, i, len(queries), rec["score"], rec["refused"], rec.get("model_used"),
                    rec["latency_s"], fmt_duration(elapsed), fmt_duration(eta), short(q),
                )

                if rec["http_error"]:
                    log.warning("[%s] HTTP error on query %d: %s", name, i, rec["http_error"])
                elif rec.get("error"):
                    log.warning("[%s] Backend returned error on query %d: %s", name, i, rec["error"])
                if rec.get("model_used") == "cache":
                    log.warning("[%s] Cache hit on query %d - this may contaminate the comparison", name, i)
                if rec.get("warnings"):
                    log.warning("[%s] Backend warnings on query %d: %s", name, i, rec["warnings"])

    except KeyboardInterrupt:
        log.warning("Interrupted by user - summarising partial results")

    run_duration = time.perf_counter() - run_start
    log.info("")
    log.info("Finished %d/%d requests in %s", done, total, fmt_duration(run_duration))
    log_summary(results, run_duration)