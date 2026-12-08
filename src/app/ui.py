from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Any

import streamlit as st

# Ensure project root is importable when running `streamlit run src/app/ui.py`
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(ROOT))

# Streamlit Cloud stores secrets in TOML (st.secrets). Bridge them to os.environ
# so existing os.getenv()-based config/LLM code works without changes.
try:
    for _k, _v in st.secrets.items():
        if isinstance(_k, str) and isinstance(_v, str):
            os.environ.setdefault(_k, _v)
except Exception:
    # No secrets configured locally; .env/os env vars may still be used.
    pass

from src.rag.query_pipeline import answer_query  # noqa: E402


APP_TITLE = "Groww MF Facts FAQ Assistant (HDFC)"
WELCOME_LINE = "I can answer factual questions about selected HDFC Mutual Fund pages on Groww."
DISCLAIMER = "Facts-only. No investment advice."
EXAMPLE_QUESTIONS = [
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?",
    "What is the minimum SIP for HDFC Mid Cap Fund Direct Growth?",
]


def _render_answer(answer: str, citation_url: str | None) -> None:
    # Escape text, then make the single citation URL clickable.
    safe = html.escape(answer)
    if citation_url:
        safe_url = html.escape(citation_url, quote=True)
        link = f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer">{safe_url}</a>'
        if safe_url in safe:
            safe = safe.replace(safe_url, link, 1)
        else:
            safe = safe + f"<br><br>Source: {link}"
    st.markdown(safe, unsafe_allow_html=True)


def _run_query(question: str) -> dict[str, Any]:
    return answer_query(question)


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="💬", layout="centered")
    st.title(APP_TITLE)
    st.caption(WELCOME_LINE)
    st.info(DISCLAIMER)

    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "pending_question" not in st.session_state:
        st.session_state.pending_question = ""

    st.subheader("Example questions")
    cols = st.columns(3)
    for i, question in enumerate(EXAMPLE_QUESTIONS):
        if cols[i].button(question, use_container_width=True, key=f"example_{i}"):
            st.session_state.pending_question = question

    # Show chat history
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "assistant":
                _render_answer(msg["content"], msg.get("citation_url"))
            else:
                st.write(msg["content"])

    # Prefer clicked example question; otherwise use chat input.
    typed = st.chat_input("Ask a factual question about the selected HDFC funds...")
    question = (st.session_state.pending_question or typed or "").strip()
    if st.session_state.pending_question:
        st.session_state.pending_question = ""

    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.write(question)

        with st.chat_message("assistant"):
            with st.spinner("Searching approved sources..."):
                result = _run_query(question)
            answer = result.get("answer", "I could not find this information in the approved sources.")
            citation_url = result.get("citation_url")
            _render_answer(answer, citation_url)

        st.session_state.messages.append(
            {"role": "assistant", "content": answer, "citation_url": citation_url}
        )

    st.divider()
    st.caption("Scope: HDFC AMC page + HDFC Large Cap Direct Growth, HDFC Flexi Cap Direct Plan Growth, HDFC ELSS Tax Saver Fund Direct Plan Growth, HDFC Mid Cap Fund Direct Growth (Groww pages only).")


if __name__ == "__main__":
    main()
