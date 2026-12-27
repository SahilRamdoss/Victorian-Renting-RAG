from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.modules.ingestion_pipeline import ingestion


@pytest.fixture
def summarizer():
    return SimpleNamespace(reply=lambda text: "CTX", prompts=[])


@pytest.fixture
def ingester(monkeypatch, summarizer):
    def respond(prompt):
        text = prompt.to_messages()[-1].content
        summarizer.prompts.append(text)
        return AIMessage(content=summarizer.reply(text))

    monkeypatch.setattr(ingestion, "ChatOpenAI", lambda **_: RunnableLambda(respond))
    monkeypatch.setattr(ingestion, "get_settings", lambda: SimpleNamespace(openai_api_key="sk-test"))
    return ingestion.Ingester()


def page(body, title="Renting"):
    return f"<html><head><title>{title}</title></head><body>{body}</body></html>"


BODY = """
<nav><p>Menu noise</p></nav>
<h1>Bonds</h1><p>A bond is a <a href="https://x/y">security deposit</a>.</p>
<h2>Refunds</h2><p>Apply online.</p>
<h3>Disputes</h3><p>Go to VCAT.</p>
<h2>Limits</h2><p>Usually one month.</p>
<table><tr><th>Rent</th><th>Max bond</th></tr><tr><td>$400</td><td>$1738</td></tr></table>
<h3>About us</h3><p>Footer noise</p>
<h2>After footer</h2><p>More noise</p>
"""


def contents(chunks):
    return [c.page_content for c in chunks]


def find(chunks, needle):
    return next(t for t in contents(chunks) if needle in t)


class TestCreateChunks:
    def test_navigation_and_footer_are_removed(self, ingester):
        text = " ".join(contents(ingester.create_chunks(page(BODY), "u")))
        assert "Menu noise" not in text
        assert "Footer noise" not in text and "More noise" not in text

    def test_chunks_are_prefixed_with_heading_path(self, ingester):
        chunks = ingester.create_chunks(page(BODY), "u")
        assert find(chunks, "VCAT").startswith("CTX Bonds - Refunds - Disputes - ")
        # A sibling h2 replaces the previous h2 and its h3
        assert find(chunks, "one month").startswith("CTX Bonds - Limits - ")

    def test_links_become_plain_text(self, ingester):
        chunk = find(ingester.create_chunks(page(BODY), "u"), "security deposit")
        assert "https://x/y" not in chunk

    def test_table_rows_become_their_own_chunks(self, ingester):
        chunks = ingester.create_chunks(page(BODY), "u")
        rows = [c for c in chunks if "Max bond: $1738" in c.page_content]
        assert len(rows) == 1
        assert rows[0].page_content == "CTX Bonds - Limits - Rent: $400; Max bond: $1738"
        assert rows[0].metadata == {"h2": "Limits", "url": "u"}

    def test_text_chunks_carry_title_and_url(self, ingester):
        for chunk in ingester.create_chunks(page("<h1>H</h1><p>body</p>"), "https://u"):
            assert chunk.metadata["url"] == "https://u"
            assert chunk.metadata["title"] == "Renting"

    def test_summarizer_sees_whole_page_and_chunk(self, ingester, summarizer):
        ingester.create_chunks(page("<h1>H</h1><p>alpha</p><h2>S</h2><p>beta</p>"), "u")
        assert all("alpha" in p and "<chunk>" in p for p in summarizer.prompts)

    def test_failed_context_keeps_the_chunk(self, ingester, summarizer):
        def reply(text):
            if "beta" in text.split("<chunk>")[1]:
                raise RuntimeError("llm down")
            return "CTX"

        summarizer.reply = reply
        chunks = ingester.create_chunks(page("<h1>H</h1><p>alpha</p><h2>S</h2><p>beta</p>"), "u")
        assert find(chunks, "alpha").startswith("CTX ")
        assert find(chunks, "beta").startswith("H - S - ")

    def test_page_without_h1_yields_no_text_chunks(self, ingester):
        assert ingester.create_chunks(page("<h2>x</h2><p>y</p>"), "u") == []

    def test_page_without_title_raises(self, ingester):
        # db_worker catches this and retries on the next run.
        with pytest.raises(IndexError):
            ingester.create_chunks("<body><h1>x</h1></body>", "u")


class TestTables:
    def rows(self, ingester, body):
        docs, soup = ingester._Ingester__extract_table_docs(page(body), "u")
        assert soup.find("table") is None
        return contents(docs)

    def test_irregular_rows_are_skipped(self, ingester):
        body = ("<table><tr><th>A</th><th>B</th></tr>"
                "<tr><td colspan='2'>wide</td></tr><tr><td>1</td><td>2</td></tr></table>")
        assert self.rows(ingester, body) == ["A: 1; B: 2"]

    def test_share_heading_is_left_out_of_prefix(self, ingester):
        body = ("<h1>Top</h1><h2>Share this page</h2>"
                "<table><tr><th>A</th></tr><tr><td>1</td></tr></table>")
        assert self.rows(ingester, body) == ["Top - A: 1"]

    def test_inline_tags_and_nbsp_are_flattened(self, ingester):
        body = "<table><tr><th>A</th></tr><tr><td><b>bo</b>nd&nbsp;<a>fee</a></td></tr></table>"
        assert self.rows(ingester, body) == ["A: bond fee"]

    @pytest.mark.parametrize("body", ["<table></table>", "<table><tr><th>A</th></tr></table>"])
    def test_table_without_data_rows(self, ingester, body):
        assert self.rows(ingester, body) == []


class TestCleanChunks:
    @staticmethod
    def chunk(text, **meta):
        return Document(page_content=text, metadata=meta)

    def clean(self, ingester, chunks):
        return contents(ingester._Ingester__clean_chunks(chunks))

    def test_share_widget_text_replaces_previous_chunk(self, ingester):
        # Pins current behaviour: the previous chunk's own text is discarded.
        chunks = [self.chunk("title", h1="T"), self.chunk("intro", h2="I"),
                  self.chunk("x" * 20 + " real text", h2="Sharethis page")]
        assert self.clean(ingester, chunks) == ["title", "real text"]
