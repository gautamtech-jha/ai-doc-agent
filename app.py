import io
import os
import urllib.parse
import zipfile
from docx import Document
from fpdf import FPDF
from google import genai
from google.genai import types
from PIL import Image, ImageEnhance, ImageOps
from pypdf import PdfReader
import streamlit as st

# --- PAGE CONFIG ---
st.set_page_config(page_title="Universal AI Workspace", page_icon="🚀", layout="wide")

# Initialize Folders & Contacts in Memory (Works immediately without extra setup)
if "folders" not in st.session_state:
    st.session_state.folders = {"General Docs": [], "Government Forms": [], "Corporate": []}
if "contacts" not in st.session_state:
    st.session_state.contacts = []

# --- API KEY SETUP ---
api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
if not api_key:
    st.error("⚠️ Missing GEMINI_API_KEY! Add it in Streamlit Settings -> Secrets.")
    st.stop()

client = genai.Client(api_key=api_key)

# --- HELPER FUNCTIONS ---
def make_docx(text):
    doc = Document()
    for line in text.split("\n"):
        if line.strip():
            doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()

def make_pdf(text):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    # Clean special characters so PDF generation never crashes
    clean_text = (
        text.replace("—", "-")
        .replace("–", "-")
        .replace("•", "*")
        .replace("“", '"')
        .replace("”", '"')
        .replace("’", "'")
    )
    clean_text = clean_text.encode("latin-1", "replace").decode("latin-1")
    for line in clean_text.split("\n"):
        pdf.multi_cell(0, 7, line)
    return bytes(pdf.output())

def extract_any_file(uploaded_file):
    name = uploaded_file.name.lower()
    if name.endswith(".txt"):
        return uploaded_file.read().decode("utf-8", errors="ignore"), None
    elif name.endswith(".docx"):
        doc = Document(uploaded_file)
        return "\n".join([p.text for p in doc.paragraphs]), None
    elif name.endswith(".pdf"):
        reader = PdfReader(uploaded_file)
        text = "\n".join([page.extract_text() or "" for page in reader.pages])
        return text, None
    elif name.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return "", types.Part.from_bytes(
            data=uploaded_file.getvalue(), mime_type=uploaded_file.type
        )
    return "", None

# --- APP HEADER ---
st.title("🚀 Universal AI Document, Media & Office Suite")
st.caption("All-in-one workspace for Corporate, Government, Photo Scan/Xerox, Video AI & Sharing.")

tab1, tab2, tab3, tab4 = st.tabs([
    "📄 Universal Doc & PDF Maker",
    "🖨️ Photo Editor & Xerox Scan",
    "🎬 Video & Audio AI Editor",
    "📁 Folders, Contacts & Links",
])

# ==========================================
# TAB 1: UNIVERSAL DOCUMENT & FORM MAKER
# ==========================================
with tab1:
    st.subheader("Create Any Document or Fill Any Form")
    col1, col2 = st.columns(2)
    with col1:
        doc_category = st.selectbox(
            "Select Work Type",
            [
                "Government Application / Form",
                "Corporate Report / SOP / Invoice",
                "Legal Agreement / Notice",
                "Resume / Cover Letter / Bio-data",
                "Custom Document (Follow Instructions)",
            ],
        )
        target_folder = st.selectbox("Save copy to Folder", list(st.session_state.folders.keys()))
    with col2:
        ref_file = st.file_uploader(
            "Upload ANY reference file (PDF, Word, TXT, or Photo of a form)",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg"],
        )

    notes = st.text_area(
        "Enter details, rough notes, or instructions:",
        height=150,
        placeholder="Example: Fill this form for Ramesh Kumar, Address: Kolkata, Date: Today. Make it formal...",
    )

    if st.button("✨ Generate Word & PDF Document", type="primary"):
        if not notes.strip() and not ref_file:
            st.warning("Please enter notes or upload a file first.")
        else:
            with st.spinner("Creating your document..."):
                extracted_text, media_part = ("", None)
                if ref_file:
                    extracted_text, media_part = extract_any_file(ref_file)

                prompt = f"""
                Create a complete, ready-to-print professional document.
                Category: {doc_category}
                Reference File Text: {extracted_text}
                User Instructions: {notes}
                Rules: Output ONLY the final document content with clean headings and structured form fields. No intro chat.
                """
                contents = [prompt, media_part] if media_part else [prompt]
                response = client.models.generate_content(
                    model="gemini-2.5-flash", contents=contents
                )
                result_text = response.text

                st.session_state["last_doc"] = result_text
                st.session_state.folders[target_folder].append({
                    "name": f"{doc_category[:15]}_{len(st.session_state.folders[target_folder])+1}",
                    "content": result_text,
                })
                st.success(f"Saved to folder: {target_folder}")

    if "last_doc" in st.session_state:
        edited_doc = st.text_area("Edit Output Before Downloading:", st.session_state["last_doc"], height=250)
        c1, c2 = st.columns(2)
        with c1:
            st.download_button(
                "📥 Download Word (.docx)",
                data=make_docx(edited_doc),
                file_name="Document.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        with c2:
            st.download_button(
                "📕 Download PDF (.pdf)",
                data=make_pdf(edited_doc),
                file_name="Document.pdf",
                mime="application/pdf",
            )

# ==========================================
# TAB 2: PHOTO EDITOR & XEROX SCANNER
# ==========================================
with tab2:
    st.subheader("Universal Photo Enhancer, Xerox Filter & Image-to-PDF")
    photo = st.file_uploader("Upload Photo / Document Scan", type=["png", "jpg", "jpeg"])

    if photo:
        img = Image.open(photo).convert("RGB")
        mode = st.radio(
            "Choose Mode",
            ["Original", "🖨️ Black & White Xerox Scan", "✨ Auto Clear & Sharp"],
            horizontal=True,
        )
        brightness = st.slider("Brightness", 0.5, 2.0, 1.0, 0.1)
        contrast = st.slider("Contrast", 0.5, 2.5, 1.0, 0.1)
        rotate_deg = st.selectbox("Rotate", [0, 90, 180, 270])

        processed = img.rotate(-rotate_deg, expand=True)
        processed = ImageEnhance.Brightness(processed).enhance(brightness)
        processed = ImageEnhance.Contrast(processed).enhance(contrast)

        if mode == "🖨️ Black & White Xerox Scan":
            processed = ImageOps.grayscale(processed)
            processed = ImageEnhance.Contrast(processed).enhance(1.8)
        elif mode == "✨ Auto Clear & Sharp":
            processed = ImageEnhance.Sharpness(processed).enhance(2.0)
            processed = ImageEnhance.Color(processed).enhance(1.2)

        st.image(processed, caption="Edited Preview", use_container_width=True)

        p1, p2, p3 = st.columns(3)
        img_buf = io.BytesIO()
        processed.save(img_buf, format="JPEG", quality=95)
        with p1:
            st.download_button("📥 Download Photo (.jpg)", img_buf.getvalue(), "Edited_Photo.jpg", "image/jpeg")

        pdf_img_buf = io.BytesIO()
        processed.convert("RGB").save(pdf_img_buf, format="PDF")
        with p2:
            st.download_button("📕 Save Photo as PDF", pdf_img_buf.getvalue(), "Scanned_Doc.pdf", "application/pdf")

        with p3:
            if st.button("🔍 Extract Text from Photo (OCR)"):
                with st.spinner("Reading text from image..."):
                    part = types.Part.from_bytes(data=img_buf.getvalue(), mime_type="image/jpeg")
                    ocr_res = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=["Extract all text and tables from this image accurately.", part],
                    )
                    st.text_area("Extracted Text:", ocr_res.text, height=200)

# ==========================================
# TAB 3: VIDEO & AUDIO AI EDITOR
# ==========================================
with tab3:
    st.subheader("Video & Audio AI Script, Subtitles & Document Converter")
    st.info("Upload a short video or audio clip (under 20MB) to extract scripts, subtitles, or formal reports.")
    media_file = st.file_uploader("Upload Video or Audio", type=["mp4", "mov", "mp3", "wav", "m4a"])
    video_task = st.selectbox(
        "What should AI do with this video/audio?",
        [
            "Transcribe full spoken text word-for-word",
            "Generate Timestamped Video Subtitles (SRT format)",
            "Turn video/meeting into a Formal Corporate/Govt Report",
            "Rewrite & improve script for social media / presentation",
        ],
    )
    if media_file and st.button("🎬 Process Video / Audio", type="primary"):
        with st.spinner("AI is watching/listening to your file..."):
            media_part = types.Part.from_bytes(
                data=media_file.getvalue(), mime_type=media_file.type
            )
            vid_res = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[f"Task: {video_task}. Provide a clean, accurate output.", media_part],
            )
            st.text_area("Video AI Output:", vid_res.text, height=250)
            st.download_button("📥 Download Result as Word", make_docx(vid_res.text), "Video_Notes.docx")

# ==========================================
# TAB 4: FOLDERS, CONTACTS & MESSAGING LINKS
# ==========================================
with tab4:
    st.subheader("📁 App Folders & Saved Contacts")
    f_col1, f_col2 = st.columns(2)

    with f_col1:
        st.markdown("### Create & Manage Folders")
        new_folder = st.text_input("New Folder Name")
        if st.button("➕ Create Folder") and new_folder.strip():
            st.session_state.folders.setdefault(new_folder.strip(), [])
            st.rerun()

        for fname, items in st.session_state.folders.items():
            with st.expander(f"📂 {fname} ({len(items)} files)"):
                if not items:
                    st.caption("Empty folder")
                else:
                    zip_buf = io.BytesIO()
                    with zipfile.ZipFile(zip_buf, "w") as zf:
                        for item in items:
                            st.write(f"• {item['name']}.txt")
                            zf.writestr(f"{item['name']}.txt", item["content"])
                    st.download_button(
                        f"📦 Download {fname} (.zip)",
                        zip_buf.getvalue(),
                        f"{fname}.zip",
                        "application/zip",
                        key=f"zip_{fname}",
                    )

    with f_col2:
        st.markdown("### Save Numbers & Send Direct Messages")
        c_name = st.text_input("Person / Client Name")
        c_phone = st.text_input("Phone Number (with country code, e.g., 919876543210)")
        if st.button("💾 Save Contact") and c_name and c_phone:
            st.session_state.contacts.append({"name": c_name, "phone": c_phone})
            st.success(f"Saved {c_name}!")

        msg_text = st.text_area("Message or Form Link to Send:", "Hello, here is your requested document/form.")
        encoded_msg = urllib.parse.quote(msg_text)

        if st.session_state.contacts:
            for idx, contact in enumerate(st.session_state.contacts):
                clean_num = "".join(filter(str.isdigit, contact["phone"]))
                wa_link = f"https://wa.me{clean_num}?text={encoded_msg}"
                st.markdown(f"**{contact['name']}** ({contact['phone']}) — [📲 Send via WhatsApp]({wa_link})")
        else:
            st.markdown(f"[📲 Share Message via WhatsApp](https://wa.me{encoded_msg})")
