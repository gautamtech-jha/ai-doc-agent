import io
import os
from docx import Document
from google import genai
import streamlit as st

# 1. Page Setup
st.set_page_config(page_title="Universal AI Doc Agent", page_icon="📄")
st.title("📄 Universal AI Documentation Agent")
st.write(
    "Turn rough notes or reference templates into ready-to-use corporate,"
    " government, or personal documents."
)

# 2. Load API Key securely from Streamlit Secrets
api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
if not api_key:
    st.error("⚠️ Missing GEMINI_API_KEY! Add it in Streamlit App Settings -> Secrets.")
    st.stop()

client = genai.Client(api_key=api_key)

# 3. Document Type & Tone Selection
doc_type = st.selectbox(
    "Select Document Category",
    [
        "Corporate Report / SOP",
        "Government Application / Formal Letter",
        "Meeting Minutes & Action Items",
        "Legal / Compliance Draft",
        "Project Proposal / Summary",
        "Custom (Follow my notes strictly)",
    ],
)

# 4. Optional Reference Template Upload
uploaded_file = st.file_uploader(
    "Optional: Upload a sample format or reference file (.docx or .txt)",
    type=["docx", "txt"],
)

reference_text = ""
if uploaded_file is not None:
    if uploaded_file.name.endswith(".txt"):
        reference_text = uploaded_file.read().decode("utf-8")
    elif uploaded_file.name.endswith(".docx"):
        doc = Document(uploaded_file)
        reference_text = "\n".join([p.text for p in doc.paragraphs])
    st.success(f"Loaded reference file: {uploaded_file.name}")

# 5. User Input Box
user_notes = st.text_area(
    "Enter your rough notes, details, names, dates, or instructions:",
    height=180,
    placeholder="Example: Write a formal application to the Municipal Commissioner requesting street light repair in Ward 12. Issue pending for 3 weeks...",
)

# 6. Helper function to convert AI text into a downloadable .docx file
def create_word_doc(content):
    doc = Document()
    for line in content.split("\n"):
        if line.strip():
            doc.add_paragraph(line)
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer

# 7. Generate Button
if st.button("✨ Generate Document", type="primary"):
    if not user_notes.strip():
        st.warning("Please enter some notes or instructions first.")
    else:
        with st.spinner("Drafting your document..."):
            prompt = f"""
            You are an expert professional documentation assistant for corporate, government, and general work.
            Task: Create a complete, properly structured, ready-to-submit document.
            Document Category: {doc_type}
            
            Reference Format / Sample (if provided, strictly match its structure and style):
            {reference_text if reference_text else "None provided. Use standard official formatting."}
            
            User Notes & Details:
            {user_notes}
            
            Rules:
            - Do not include conversational filler like "Here is your document". Output ONLY the final document text.
            - Use clear headings, formal language, and placeholders like [Date] or [Signature] only where information is missing.
            """

            try:
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                final_text = response.text

                st.subheader("Generated Document Preview")
                st.text_area("Result", final_text, height=300)

                # Download Button
                docx_file = create_word_doc(final_text)
                st.download_button(
                    label="📥 Download as Word File (.docx)",
                    data=docx_file,
                    file_name="AI_Generated_Document.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            except Exception as e:
                st.error(f"Error generating document: {e}")
