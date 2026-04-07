# chat_chain.py — Citation-aware LLM chain for enterprise policy Q&A
from langchain_groq import ChatGroq
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
import re
import json
import logging

logger = logging.getLogger(__name__)


def filter_thinking_process(text):
    return re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()


# ══════════════════════════════════════════════════════════
#  CITATION EXTRACTION
# ══════════════════════════════════════════════════════════

def extract_inline_citations(text: str) -> list:
    """Extract [Document, Page X, Section: Y] citations from LLM output."""
    pattern = r'\[([^\[\]]+?,\s*Page\s*\d+[^\[\]]*)\]'
    return re.findall(pattern, text)


def parse_cited_response(response_text: str, all_sources: list) -> list:
    """
    Parse LLM response into structured answer objects with per-claim citations.
    
    Each bullet or paragraph gets only the citations it actually contains
    (extracted from inline [Document, Page X, Section: Y] references).
    """
    paragraphs = []
    lines = response_text.split('\n')
    current_category = None

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Check for category header
        if line and not line.startswith('•') and not line.startswith('-') and not line.startswith('*'):
            # It's a category header if it doesn't contain citations and is short
            if len(line) < 100 and '[' not in line:
                current_category = line.rstrip(':')
                continue

        # It's a content line (bullet or free text)
        text = re.sub(r'^[•\-\*]\s*', '', line).strip()
        if not text:
            continue

        # Extract per-claim citations from this specific line
        inline_refs = extract_inline_citations(text)
        
        # Build reference string from inline citations
        if inline_refs:
            reference = "; ".join(inline_refs)
        else:
            # Fallback: use first source if available
            reference = all_sources[0] if all_sources else ""

        paragraphs.append({
            "category": current_category,
            "text": text,
            "answer": text,
            "reference": reference,
        })

    return paragraphs


# ══════════════════════════════════════════════════════════
#  SMART LLM CHAIN (Citation-Aware)
# ══════════════════════════════════════════════════════════

SMART_TEMPLATE = """You are GRC360.ai — an enterprise compliance and policy AI assistant.
You help employees find answers across organizational policy documents (HR policies, risk frameworks, compliance regulations, etc.).

INSTRUCTIONS:
1. Answer the user's question based ONLY on the provided document context below.
2. For EVERY factual claim, you MUST cite the source inline using this exact format:
   [Document Name, Page X, Section: Y]
   Example: "Employees are entitled to 10 days of paid sick leave per year [HR Leave Policy.pdf, Page 12, Section: Sick Leave]."
3. If relevant information spans multiple documents, cite each source where it appears.
4. Group your response by these categories ONLY if they exist in the context:
   - Laws & Regulations
   - Standards
   - Policies
   - Processes or Procedures
   - Guidelines
5. If a category has no relevant context, omit it entirely.
6. If the answer is not found in any document, respond: "This information is not found in the uploaded documents."
7. Use a professional, audit-ready tone. Be concise but thorough.
8. For greetings like "Hi" or "Hello", respond with a single-line greeting and your name.

PREVIOUS CONVERSATION:
{chat_history}

DOCUMENT CONTEXT (with source tags):
{context}

USER QUESTION: {question}

Remember: ALWAYS cite sources inline using [Document Name, Page X, Section: Y] format."""


def setup_smart_llm_chain(context_text, question, chat_history, sources):
    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.2)

    prompt = ChatPromptTemplate.from_template(SMART_TEMPLATE)

    return (
        RunnableLambda(lambda x: {
            "context": context_text,
            "question": x["question"] if isinstance(x, dict) else str(x),
            "chat_history": x.get("chat_history", "") if isinstance(x, dict) else "",
        })
        | prompt
        | llm
        | StrOutputParser()
        | RunnableLambda(lambda x: filter_thinking_process(str(x)))
        | RunnableLambda(lambda x: parse_cited_response(str(x), sources))
    )


# ══════════════════════════════════════════════════════════
#  RESPONSE FORMATTING
# ══════════════════════════════════════════════════════════

def transform_answer_to_indexed_format(parsed_answer):
    """Transform parsed answer list into indexed JSON format with category keys."""
    if not isinstance(parsed_answer, list):
        return {
            "0": {
                "answer": str(parsed_answer),
                "reference": ""
            }
        }

    result = {}
    for item in parsed_answer:
        category = item.get("category", "General") or "General"
        reference = item.get("reference", "")
        result[category] = {
            "answer": item.get("text", item.get("answer", "")),
            "reference": reference
        }

    return result


# ══════════════════════════════════════════════════════════
#  DEFAULT / FALLBACK CHAIN
# ══════════════════════════════════════════════════════════

def setup_default_chain():
    """Returns a static message when no documents are available."""
    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.3)
    template = "This information is not found in the uploaded documents. Please upload relevant policy documents first.\n\nSource References:\n(No documents available)"

    return RunnableLambda(lambda x: template)
