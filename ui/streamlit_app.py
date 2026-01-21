# ui/streamlit_app.py

import os
import requests
import streamlit as st

# In docker, backend will be reachable as http://backend:8000
DEFAULT_BACKEND_URL = "http://localhost:8000"
BACKEND_URL = os.getenv("BACKEND_URL", DEFAULT_BACKEND_URL)

st.set_page_config(page_title="Trusted RAG", layout="wide")
st.title("🔍 Trusted RAG System")

st.sidebar.header("Settings")
backend_url = st.sidebar.text_input("Backend URL", BACKEND_URL)
debug_mode = st.sidebar.checkbox("Enable debug info", value=False)

st.markdown("Enter your question below. The system will retrieve documents, "
            "filter them, generate an answer with citations, and fact-check it.")

query = st.text_area("Query", placeholder="Ask a question about your indexed documents...")

if st.button("Run Trusted RAG"):
    if not query.strip():
        st.warning("Please enter a query.")
    else:
        with st.spinner("Running trusted RAG pipeline..."):
            try:
                resp = requests.post(
                    f"{backend_url}/api/query",
                    json={"query": query, "debug": debug_mode},
                    timeout=120,
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                st.error(f"Error calling backend: {e}")
            else:
                st.subheader("🧠 Answer")
                st.write(data.get("answer", ""))

                col1, col2 = st.columns(2)
                with col1:
                    st.metric("Factual score", f"{data.get('factual_score', 0):.2f}")
                with col2:
                    st.metric("Retries", data.get("retries", 0))

                st.subheader("📚 Sources")
                sources = data.get("sources", [])
                if not sources:
                    st.info("No sources found (or answer didn't cite any chunks).")
                else:
                    for src in sources:
                        st.markdown(f"**[{src['id']}]** {src['source']}")
                        st.code(src.get("snippet", ""), language="markdown")

                if debug_mode and data.get("debug_info"):
                    st.subheader("🔬 Debug Info")
                    debug = data["debug_info"]
                    st.write("**Retrieved chunk IDs:**", debug.get("retrieved_chunk_ids", []))
                    st.write("**Filtered chunk IDs:**", debug.get("filtered_chunk_ids", []))

st.markdown("---")
st.caption("Trusted RAG • self-correcting, fact-checked retrieval-augmented generation.")
