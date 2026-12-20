from openai import OpenAI
from db.database import OPENAI_API_KEY, LLM_MODEL
from retrieval.merger import get_context_for_question
from memory.memory_manager import memory_manager
from qa.citations import build_sources, cited_source_numbers, invalid_source_numbers
from qa.research_workflows import research_system_prompt
from retrieval.vector_search import search_chunks

client = OpenAI(api_key=OPENAI_API_KEY)

def ask(question: str, paper_id: str = None, session_id: str = "default") -> dict:
    """
    Main QA function. Takes a plain English question and returns
    a grounded answer with citations.

    Steps:
    1. Log question to session buffer (Phase 4)
    2. Retrieve relevant chunks from ChromaDB (Phase 2)
    3. Get graph context from Neo4j (Phase 3)
    4. Get memory context from MemoryManager (Phase 4)
    5. Build prompt and send to GPT-4o-mini
    6. Save answer to memory and return
    """
    print(f"\nQuestion: {question}")

    # Step 1: Log question to session buffer
    memory_manager.before_question(question, session_id=session_id)

    # Step 2 + 3: Retrieve chunks + graph context
    context = get_context_for_question(question, paper_id=paper_id)
    print(f"Retrieved {len(context['chunks'])} chunks")

    # Step 4: Get memory context (annotations + history + session)
    memory_context = memory_manager.get_full_context(
        paper_id=paper_id or "",
        current_question=question,
        session_id=session_id
    )

    # Step 5: Build the full prompt
    if not context["chunks"]:
        answer = "I couldn't find supporting passages in the selected papers, so I can't answer this from your library."
    else:
        system_prompt = """You are an expert research paper assistant.
Answer accurately and concisely using ONLY the numbered paper excerpts supplied below.
Cite every factual claim with one or more exact excerpt markers, such as [1].
Do not invent citation numbers. If the excerpts do not answer the question, say so clearly.
Notes, graph context, and conversation history can guide interpretation but are not evidence."""

        user_parts = []
        if context["graph_context"]:
            user_parts.append(f"Paper context (not evidence):\n{context['graph_context']}")
        if memory_context:
            user_parts.append(f"Notes and conversation history (not evidence):\n{memory_context}")
        user_parts.append(f"Numbered paper excerpts:\n{context['chunks_text']}")
        user_parts.append(f"Question: {question}")
        user_message = "\n\n".join(user_parts)

        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            max_tokens=800,
            temperature=0.1
        )
        answer = response.choices[0].message.content
        if not answer:
            raise RuntimeError("The language model returned an empty answer.")

    # Step 6: Save to memory
    memory_manager.after_answer(
        question,
        answer,
        paper_id=paper_id,
        session_id=session_id
    )

    print(f"Answer generated ({len(answer)} chars)")

    return {
        "question": question,
        "session_id": session_id,
        "answer": answer,
        "sources": context["sources"],
        "chunks_used": len(context["chunks"]),
        "cited_source_numbers": cited_source_numbers(answer, len(context["sources"])),
        "invalid_citation_numbers": invalid_source_numbers(answer, len(context["sources"]))
    }


def compare_papers(question: str, paper_ids: list[str], mode: str = "comparison") -> dict:
    if not question.strip():
        raise ValueError("Enter a research question or review focus.")
    if len(paper_ids) < 2 or len(paper_ids) > 4:
        raise ValueError("Select between two and four papers for this workflow.")
    system_prompt = research_system_prompt(mode)

    chunks = []
    result_limit = 5 if mode == "literature_review" else 3
    for paper_id in paper_ids:
        paper_chunks = search_chunks(question, paper_id=paper_id, n_results=result_limit)
        if not paper_chunks:
            raise ValueError(f"No supporting passages were found for selected paper {paper_id}.")
        chunks.extend(paper_chunks)
    if not chunks:
        return {"answer": "No supporting passages were found in the selected papers.", "sources": []}

    sources = build_sources(chunks)
    excerpts = "\n\n".join(
        f"{source['citation']} Paper: {source['title']} | Section: {source['section']} | "
        f"Page: {source['page']}\n{source['excerpt']}"
        for source in sources
    )
    task_label = "Literature review focus" if mode == "literature_review" else "Comparison task"
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"{task_label}: {question}\n\nNumbered excerpts:\n{excerpts}"
            }
        ],
        max_tokens=1600 if mode == "literature_review" else 1200,
        temperature=0.1
    )
    answer = response.choices[0].message.content
    if not answer:
        raise RuntimeError("The language model returned an empty comparison.")
    return {
        "mode": mode,
        "answer": answer,
        "sources": sources,
        "cited_source_numbers": cited_source_numbers(answer, len(sources)),
        "invalid_citation_numbers": invalid_source_numbers(answer, len(sources))
    }