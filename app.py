import streamlit as st
from langchain_community.document_loaders import UnstructuredPDFLoader
from langchain_groq import ChatGroq
from langchain_core.output_parsers import StrOutputParser
from langchain.prompts import ChatPromptTemplate
from langchain.schema.runnable import RunnableLambda
import tempfile
import os
import shutil
from dotenv import load_dotenv
import re
from datetime import datetime
from magic_pdf.data.data_reader_writer import FileBasedDataWriter, FileBasedDataReader
from magic_pdf.data.dataset import PymuDocDataset
from magic_pdf.model.doc_analyze_by_custom_model import doc_analyze
from magic_pdf.config.enums import SupportedPdfParseMethod

# Load environment variables
load_dotenv()

# Suppress warnings
import warnings
warnings.filterwarnings('ignore')

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"

def load_css():
    st.markdown("""
        <style>
        /* Main layout */
        .main-title {
            color: #1E3A8A;
            font-size: 2.5rem;
            font-weight: 700;
            text-align: center;
            padding: 1rem;
            margin-bottom: 2rem;
            border-bottom: 3px solid #3B82F6;
        }

        /* Chat messages */
        .chat-message {
            padding: 1.5rem;
            border-radius: 0.5rem;
            margin: 1rem 0;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }

        .user-message {
            background-color: #F3F4F6;
            border-left: 4px solid #3B82F6;
        }

        .assistant-message {
            background-color: #EFF6FF;
            border-left: 4px solid #1D4ED8;
        }

        .timestamp {
            color: #6B7280;
            font-size: 0.8rem;
            margin-top: 0.5rem;
        }

        /* File uploader */
        .uploadFile {
            border: 2px dashed #3B82F6;
            border-radius: 0.5rem;
            padding: 1rem;
            margin: 1rem 0;
        }

        /* Status messages */
        .status-message {
            padding: 1rem;
            border-radius: 0.5rem;
            margin: 1rem 0;
        }

        .success-message {
            background-color: #D1FAE5;
            border-left: 4px solid #059669;
        }

        .error-message {
            background-color: #FEE2E2;
            border-left: 4px solid #DC2626;
        }

        /* Streamlit elements override */
        .stTextInput > div > div > input {
            background-color: white;
            border: 1px solid #E5E7EB;
            border-radius: 0.5rem;
            padding: 0.75rem;
        }

        .stTextInput > div > div > input:focus {
            border-color: #3B82F6;
            box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.2);
        }

        .stButton > button {
            background-color: #3B82F6;
            color: white;
            border-radius: 0.5rem;
            padding: 0.5rem 1.5rem;
            border: none;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }

        .stButton > button:hover {
            background-color: #2563EB;
        }

        .sidebar .sidebar-content {
            background-color: #F8FAFC;
        }
        </style>
    """, unsafe_allow_html=True)


def process_with_magic_pdf(pdf_bytes, lang='eng'):

    # Create dataset instance
    ds = PymuDocDataset(pdf_bytes)
    infer_result = ds.apply(doc_analyze, ocr=True, lang=lang)

    pipe_result = infer_result.pipe_ocr_mode(None)
   
    # Extract structured text
    structured_text = pipe_result.get_content_list("")
    formatted_text = "\n\n".join(section["text"] for section in structured_text if "text" in section)
    
    return formatted_text


def get_default_guidance():
    """Provide guidance when no document is uploaded."""
    guidance_messages = [
        "Welcome to Grc360, your Document AI Assistant! 📄🤖",
        "",
        "I'm here to help you analyze various types of documents:",
        "• Understanding regulations & policies 📝",
        "• Procedures and other documents 📚",
        "• Financial Reports 💼",
        "• Academic Documents 🎓",
        "• Technical Manuals 🛠️",
        "",
        "How to get started:",
        "1. Use the file uploader to select a PDF document",
        "2. Choose your preferred OCR and language settings",
        "3. Select an AI model for analysis",
        "4. Ask questions about your document",
        "",
        "Tips:",
        "• Supports PDF documents",
        "• OCR available for scanned documents",
        "• Multilingual support (English & Arabic)",
        "",
        "Ready to analyze your document? Let's begin! 🚀"
    ]
    return "\n".join(guidance_messages)

def setup_default_chain():
    """Create a default conversational chain for guidance."""
    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.3)

    template = """You are a friendly AI assistant for Grc360, a Document AI application. Your role is to help users understand how to use the app and what it can do, even before they upload a document. Be encouraging, conversational, and clear in your responses.

    Previous conversation:
    {chat_history}

    User Question/Prompt: {user_input}

    Respond in a helpful and engaging manner, as if chatting with the user. If they ask about features, explain them briefly. If they seem unsure, offer encouragement and simple next steps."""
    
    prompt = ChatPromptTemplate.from_template(template)

    chain = (
        RunnableLambda(lambda x: {
            "chat_history": format_chat_history(st.session_state.chat_history),
            "user_input": x["user_input"]
        })
        | prompt
        | llm
        | StrOutputParser()
    )
    return chain


def setup_llm_chain(uploaded_file, llm_model, use_ocr=False, ocr_lang='eng'):
    temp_dir = tempfile.mkdtemp()
    temp_path = os.path.join(temp_dir, uploaded_file.name)

    try:
        with open(temp_path, "wb") as f:
            f.write(uploaded_file.getbuffer())

        if use_ocr:
            with open(temp_path, "rb") as f:
                pdf_bytes = f.read()
            full_text = process_with_magic_pdf(pdf_bytes, lang=ocr_lang)  # Handle both 'eng' and 'ar'
            st.session_state.ocr_results = full_text
        else:
            loader = UnstructuredPDFLoader(temp_path)
            data = loader.load()
            full_text = "\n\n".join([doc.page_content for doc in data])

        llm = ChatGroq(model=llm_model, temperature=0)

        template = """You are an AI assistant analyzing documents. Answer the question based ONLY on the provided document.

        Document:
        {document}

        Question: {question}

        Previous conversation context:
        {chat_history}

        Provide detailed analysis with references to relevant sections."""

        prompt = ChatPromptTemplate.from_template(template)
        chain = (
            RunnableLambda(lambda x: {
                "document": full_text,
                "question": x["question"],
                "chat_history": x["chat_history"]
            })
            | prompt
            | llm
            | StrOutputParser()
        )
        return chain
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def initialize_session_state():
    if 'chat_history' not in st.session_state:
        st.session_state.chat_history = [{
            "question": "",
            "answer": "Welcome to Grc360, your Document AI Assistant! How can I assist you today?",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }]
    if 'current_file' not in st.session_state:
        st.session_state.current_file = None
    if 'chain' not in st.session_state:
        st.session_state.chain = None
    if 'question' not in st.session_state:
        st.session_state.question = ""
    if 'ocr_results' not in st.session_state:
        st.session_state.ocr_results = None

def format_chat_history(chat_history):
    return "\n\n".join([
        f"User: {entry['question']}\nAssistant: {entry['answer']}"
        for entry in chat_history if entry['question'] or entry['answer']
    ])

def display_chat_message(role, content, timestamp=None):
    message_class = f"chat-message {'user-message' if role == 'user' else 'assistant-message'}"
    import html
    content = html.escape(content)
    st.markdown(f"""
        <div class="{message_class}">
            <strong>{role.title()}:</strong> {content}
            <div class="timestamp">{timestamp}</div>
        </div>
    """, unsafe_allow_html=True)

def filter_thinking_process(text):
    think_pattern = r'<think>.*?</think>'
    filtered_text = re.sub(think_pattern, '', text, flags=re.DOTALL)
    return filtered_text.strip()

def handle_user_input():
    if st.session_state.question:
        with st.spinner("Generating response..."):
            try:
                if not st.session_state.current_file:
                    chain = setup_default_chain()
                    answer = chain.invoke({"user_input": st.session_state.question})
                else:
                    answer = st.session_state.chain.invoke({
                        "question": st.session_state.question,
                        "chat_history": format_chat_history(st.session_state.chat_history)
                    })

                st.session_state.chat_history.append({
                    "question": st.session_state.question,
                    "answer": filter_thinking_process(answer),
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
                st.session_state.question = ""
            except Exception as e:
                st.error(f"Error: {str(e)}")

def main():
    st.set_page_config(
        page_title="Document AI Assistant",
        page_icon="📄",
        layout="wide"
    )

    load_css()
    initialize_session_state()

    st.markdown('<h1 class="main-title">Document AI Assistant</h1>', unsafe_allow_html=True)

    with st.sidebar:
        st.header("Settings")
        use_ocr = st.checkbox("Enable OCR for scanned documents", False)
        ocr_lang = st.selectbox(
            "Select OCR Language",
            ["eng"],
            help="Choose the language for OCR processing"
        )
        llm_model = st.selectbox(
            "Select Model",
            ["llama-3.3-70b-versatile"],
            help="Choose the AI model for analysis"
        )
        if st.button("Clear Chat"):
            st.session_state.chat_history = [{
                "question": "",
                "answer": "Welcome to Grc360, your Document AI Assistant! How can I assist you today?",
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }]
            st.session_state.current_file = None
            st.session_state.ocr_results = None
            st.rerun()

    if not st.session_state.current_file:
        st.info(get_default_guidance())

    uploaded_file = st.file_uploader(
        "Upload your document (PDF)",
        type=["pdf"]
    )

    if uploaded_file:
        file_changed = st.session_state.current_file != uploaded_file.name
        if file_changed:
            with st.spinner("Processing document..."):
                try:
                    st.session_state.chain = setup_llm_chain(
                        uploaded_file,
                        llm_model,
                        use_ocr=use_ocr,
                        ocr_lang=ocr_lang
                    )
                    st.session_state.current_file = uploaded_file.name
                    st.success(f"Processed: {uploaded_file.name}")
                except Exception as e:
                    st.error(f"Error processing document: {str(e)}")
                    st.stop()

        if st.session_state.ocr_results and use_ocr:
            with st.expander("View OCR Results"):
                st.text_area("Extracted Text", st.session_state.ocr_results, height=300)

    st.text_input(
        "Ask a question about your document or get guidance",
        key="question",
        on_change=handle_user_input,
        placeholder="Type your question here..."
    )

    if st.session_state.chat_history:
        for chat in reversed(st.session_state.chat_history):
            if chat['question']:
                display_chat_message("user", chat['question'], chat['timestamp'])
            if chat['answer']:
                display_chat_message("assistant", chat['answer'], chat['timestamp'])

if __name__ == "__main__":
    main()
