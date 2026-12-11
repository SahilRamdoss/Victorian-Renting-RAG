from sqlalchemy.orm import Session
from app.core.db import Sessionlocal
from datetime import date
from sqlalchemy import select, func
from app.models import Document, Chunk
from bs4 import BeautifulSoup
from backend.app.modules.ingestion_pipeline.ingestion import Ingester
from app.core.config import get_settings
import logging
from langchain_openai import OpenAIEmbeddings


log = logging.getLogger("ingestion")


class DB_Worker:

    def __init__(self):
        self.__ingester = Ingester()
        self.__embedder = OpenAIEmbeddings(model=get_settings().embedding_model)

    def get_lastmods(self) -> dict[str, date]:
        with Sessionlocal() as db:
            return {url: lastmod for url, lastmod in db.execute(select(Document.url, Document.lastmod))}

    def sync_documents(self, pages: list[tuple[str, str, date]], sitemap_urls: set[str]) -> None:
        if not sitemap_urls:
            raise ValueError("Empty sitemap; refusing to sync")

        with Sessionlocal() as db:
            existing = {doc.url: doc for doc in db.scalars(select(Document))}

            for url, html, lastmod in pages:
                try:
                    doc = existing.get(url)
                    if doc is None:
                        doc = Document(url=url, title=self.__extract_title(html), lastmod=lastmod)
                        db.add(doc)
                    else:
                        doc.title = self.__extract_title(html)
                        doc.lastmod = lastmod
                        doc.fetched_last = func.now()
                    doc.chunks = self.__build_chunks(html, url)
                    db.commit()
                    log.info("Saved %s (%d chunks)", url, len(doc.chunks))
                except Exception:
                    db.rollback()
                    log.exception("Failed to process %s; will retry next run", url)

            for url in existing.keys() - sitemap_urls:
                db.delete(existing[url])
                log.info("Deleted %s (no longer in sitemap)", url)
            db.commit()

    def __extract_title(self, html:str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        return soup.title.get_text(strip=True) if soup.title else ""

    def __build_chunks(self, html: str, url: str) -> list[Chunk]:
        lc_chunks = [c for c in self.__ingester.create_chunks(html=html, url=url)
                    if c.page_content.strip()]
        if not lc_chunks:
            return []
        vectors = self.__embedder.embed_documents([c.page_content for c in lc_chunks])
        return [
            Chunk(content=c.page_content, meta=c.metadata, embedding=v)
            for c, v in zip(lc_chunks, vectors)
        ]