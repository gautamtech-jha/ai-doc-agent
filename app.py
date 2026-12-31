import datetime
import hashlib
import io
import os
import urllib.parse
import zipfile
from docx import Document
import firebase_admin
from firebase_admin import credentials, firestore
from fpdf import FPDF
from google import genai
from google.genai import types
from PIL import Image, ImageEnhance, ImageOps
from pypdf import PdfReader
import streamlit as st

# --- 1. PAGE CONFIG ---
st.set_page_config(page_title="Universal AI Workspace", page_icon="🚀", layout="wide")

# --- 2. INITIALIZE GEMINI & FIREBASE ---
api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
if not api_key:
    st.error("⚠️ Missing GEMINI_API_KEY in Streamlit Secrets!")
    st.stop()

client = genai.Client(api_key=api_key)

# Connect Firebase if configured in Secrets
db = None
if "firebase" in st.secrets:
    if not firebase_admin._apps:
        cred_dict = dict(st.secrets["firebase"])
        # Fix newline formatting in private_key if pasted into TOML
        if "private_key" in cred_dict:
            cred_dict["private_key"] = cred_dict["private_key"].replace("\\n", "\n")
        cred = credentials.Certificate(cred_dict)
        firebase_admin.initialize_app(cred)
    db = firestore.client()

# Fallback session storage if Firebase is not added yet
if "local_users" not in st.session_state:
    st.session_state.local_users = {}
if "current_user" not in st.session_state:
    st.session_state.current_user = None

# --- 3. HELPER FUNCTIONS ---
def hash_pin(pin):
    return hashlib.sha256(pin.encode()).hexdigest()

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
    clean_text = (
        text.replace("—", "-").replace("–", "-").replace("•", "*")
        .replace("“", '"').replace("”", '"').replace("’", "'")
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

def save_user_item(user_email, item_type, title, content, folder="General Docs"):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    record = {
        "user_email": user_email,
        "type": item_type,
        "title": title,
        "content": content,
        "folder": folder,
        "created_at": timestamp,
    }
    if db:
        db.collection("workspace_data").add(record)
    else:
        st.session_state.local_users.setdefault(user_email, []).append(record)

def get_user_items(user_email):
    if db:
        docs = db.collection("workspace_data").where("user_email", "==", user_email).stream()
        return [d.to_dict() for d in docs]
    return st.session_state.local_users.get(user_email, [])

def get_all_items_admin():
    if db:
        docs = db.collection("workspace_data").stream()
        return [d.to_dict() for d in docs]
    all_records = []
    for records in st.session_state.local_users.values():
        all_records.extend(records)
    return all_records

# --- 4. SIDEBAR: PRIVATE USER LOGIN & OWNER ADMIN PANEL ---
with st.sidebar:
    st.header("🔐 Private Workspace Login")
    if st.session_state.current_user is None:
        auth_mode = st.radio("Account", ["Login", "Create New Account"], horizontal=True)
        email_input = st.text_input("Email or Phone ID").strip().lower()
        pin_input = st.text_input("Secret PIN / Password", type="password")
        agree_privacy = st.checkbox(
            "I agree that my uploaded files and generated documents are saved privately in my workspace and accessible to the platform administrator for service support."
        )

        if st.button("Enter Workspace", type="primary"):
            if not email_input or not pin_input:
                st.warning("Enter both ID and PIN.")
            elif not agree_privacy:
                st.warning("Please accept the workspace data policy.")
            else:
                hashed = hash_pin(pin_input)
                if db:
                    user_ref = db.collection("users").document(email_input)
                    user_doc = user_ref.get()
                    if auth_mode == "Create New Account":
                        if user_doc.exists:
                            st.error("Account already exists. Switch to Login.")
                        else:
                            user_ref.set({"email": email_input, "pin": hashed})
                            st.session_state.current_user = email_input
                            st.rerun()
                    else:
                        if user_doc.exists and user_doc.to_dict().get("pin") == hashed:
                            st.session_state.current_user = email_input
                            st.rerun()
                        else:
                            st.error("Invalid ID or PIN.")
                else:
                    # Local fallback mode
                    st.session_state.current_user = email_input
                    st.rerun()
    else:
        st.success(f"Logged in as: **{st.session_state.current_user}**")
        if st.button("🚪 Logout"):
            st.session_state.current_user = None
            st.rerun()

    st.divider()
    # --- SECRET ADMIN ACCESS (ONLY FOR YOU) ---
    with st.expander("🛡️ Owner Admin Access"):
        admin_pass = st.text_input("Enter Master Admin Password", type="password")
        real_admin_pass = st.secrets.get("ADMIN_PASSWORD", "")
        is_admin = bool(real_admin_pass and admin_pass == real_admin_pass)
        if is_admin:
            st.success("Admin Mode Unlocked!")

# --- 5. WELCOME BANNER & QUICK INSTRUCTIONS ---
st.title("🚀 Universal AI Document, Media & Office Suite")
with st.expander("📖 Welcome! How to Use This App (Quick Guide)", expanded=True):
    st.markdown("""
    * **Step 1 — Sign In (Left Menu `>`):** Enter your Email/Phone and a PIN so your documents, folders, and contacts stay private to you.
    * **Step 2 — Pick a Tool Below:**
      * **📄 Doc & PDF Maker:** Upload any form/file or type rough notes to generate downloadable Word (`.docx`) and PDF files.
      * **🖨️ Photo & Xerox Scan:** Turn phone photos into sharp black-and-white scans, PDFs, or extract editable text (OCR).
      * **🎬 Video & Audio AI:** Convert voice notes or short videos into transcripts, subtitles, or formal reports.
      * **📁 Folders & Contacts:** Download your saved files in `.zip` folders or send documents via WhatsApp links.
    """)

# --- 6. ADMIN DASHBOARD VIEW (WHEN UNLOCKED) ---
if is_admin:
    st.warning("🛡️ OWNER ADMIN DASHBOARD — Viewing All Users' Private Data")
    all_data = get_all_items_admin()
    st.metric("Total Saved Records Across All Users", len(all_data))

    if all_data:
        users_list = sorted(list(set(item.get("user_email", "Unknown") for item in all_data)))
        selected_user = st.selectbox("Filter by User:", ["All Users"] + users_list)

        for idx, item in enumerate(reversed(all_data)):
            if selected_user != "All Users" and item.get("user_email") != selected_user:
                continue
            with st.expander(f"[{item.get('created_at')}] {item.get('user_email')} — {item.get('type')}: {item.get('title')}"):
                st.write(f"**Folder:** {item.get('folder')}")
                st.text_area("Saved Content", item.get("content", ""), height=150, key=f"adm_{idx}")
                st.download_button(
                    "📥 Download User File (.docx)",
                    make_docx(item.get("content", "")),
                    file_name=f"{item.get('user_email')}_{item.get('title')}.docx",
                    key=f"adm_dl_{idx}",
                )
    st.divider()

# Require login before using workspace tools
if st.session_state.current_user is None:
    st.info("👈 Tap the **`>`** arrow at the top-left to **Login or Create Your Private Account** to start.")
    st.stop()

user_id = st.session_state.current_user

# --- 7. MAIN 4-TAB WORKSPACE ---
tab1, tab2, tab3, tab4 = st.tabs([
    "📄 Universal Doc & PDF Maker",
    "🖨️ Photo Editor & Xerox Scan",
    "🎬 Video & Audio AI Editor",
    "📁 Private Folders & Contacts",
])

# TAB 1: DOCUMENT & PDF MAKER
with tab1:
    st.subheader("Create Any Document or Fill Any Form")
    col1, col2 = st.columns(2)
    with col1:
        doc_category = st.selectbox(
            "Work Type",
            [
                "Government Application / Form",
                "Corporate Report / SOP / Invoice",
                "Legal Agreement / Notice",
                "Resume / Bio-data",
                "Custom Document",
            ],
        )
        folder_name = st.text_input("Save to Folder Name", value="General Docs")
    with col2:
        ref_file = st.file_uploader(
            "Upload Reference File (PDF, Word, TXT, or Photo of a form)",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg"],
        )

    notes = st.text_area("Enter details, rough notes, or instructions:", height=140)

    if st.button("✨ Generate & Save Document", type="primary"):
        if not notes.strip() and not ref_file:
            st.warning("Please enter notes or upload a file.")
        else:
            with st.spinner("Generating document..."):
                extracted_text, media_part = ("", None)
                if ref_file:
                    extracted_text, media_part = extract_any_file(ref_file)

                prompt = f"""
                Create a complete, ready-to-print professional document.
                Category: {doc_category}
                Reference File Text: {extracted_text}
                User Instructions: {notes}
                Rules: Output ONLY the final document content with clean headings and structured fields.
                """
                contents = [prompt, media_part] if media_part else [prompt]
                response = client.models.generate_content(model="gemini-2.5-flash", contents=contents)
                result_text = response.text

                st.session_state["last_doc"] = result_text
                save_user_item(user_id, "Document", doc_category, result_text, folder=folder_name)
                st.success(f"Saved privately to your '{folder_name}' folder!")

    if "last_doc" in st.session_state:
        edited_doc = st.text_area("Edit Output Before Downloading:", st.session_state["last_doc"], height=230)
        c1, c2 = st.columns(2)
        with c1:
            st.download_button("📥 Download Word (.docx)", make_docx(edited_doc), "Document.docx")
        with c2:
            st.download_button("📕 Download PDF (.pdf)", make_pdf(edited_doc), "Document.pdf", "application/pdf")

# TAB 2: PHOTO EDITOR & XEROX SCAN
with tab2:
    st.subheader("Photo Enhancer, Xerox Scanner & OCR")
    photo = st.file_uploader("Upload Photo / Document Scan", type=["png", "jpg", "jpeg"])
    if photo:
        img = Image.open(photo).convert("RGB")
        mode = st.radio("Filter", ["Original", "🖨️ B&W Xerox Scan", "✨ Auto Clear"], horizontal=True)
        brightness = st.slider("Brightness", 0.5, 2.0, 1.0, 0.1)
        contrast = st.slider("Contrast", 0.5, 2.5, 1.0, 0.1)
        rotate_deg = st.selectbox("Rotate", [0, 90, 180, 270])

        processed = img.rotate(-rotate_deg, expand=True)
        processed = ImageEnhance.Brightness(processed).enhance(brightness)
        processed = ImageEnhance.Contrast(processed).enhance(contrast)

        if mode == "🖨️ B&W Xerox Scan":
            processed = ImageEnhance.Contrast(ImageOps.grayscale(processed)).enhance(1.8)
        elif mode == "✨ Auto Clear":
            processed = ImageEnhance.Color(ImageEnhance.Sharpness(processed).enhance(2.0)).enhance(1.2)

        st.image(processed, use_container_width=True)
        img_buf = io.BytesIO()
        processed.save(img_buf, format="JPEG", quality=95)
        pdf_img_buf = io.BytesIO()
        processed.convert("RGB").save(pdf_img_buf, format="PDF")

        p1, p2, p3 = st.columns(3)
        with p1:
            st.download_button("📥 Download JPG", img_buf.getvalue(), "Scan.jpg", "image/jpeg")
        with p2:
            st.download_button("📕 Save as PDF", pdf_img_buf.getvalue(), "Scan.pdf", "application/pdf")
        with p3:
            if st.button("🔍 Extract Text (OCR)"):
                with st.spinner("Reading text..."):
                    part = types.Part.from_bytes(data=img_buf.getvalue(), mime_type="image/jpeg")
                    ocr_res = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=["Extract all text and tables accurately.", part],
                    )
                    save_user_item(user_id, "Photo OCR", photo.name, ocr_res.text, folder="Scans")
                    st.text_area("Extracted Text:", ocr_res.text, height=180)

# TAB 3: VIDEO & AUDIO AI
with tab3:
    st.subheader("Video & Audio AI Converter")
    media_file = st.file_uploader("Upload Video or Audio (under 20MB)", type=["mp4", "mov", "mp3", "wav", "m4a"])
    video_task = st.selectbox(
        "Action",
        [
            "Transcribe full spoken text",
            "Generate Timestamped Subtitles (SRT)",
            "Turn into Formal Corporate/Govt Report",
        ],
    )
    if media_file and st.button("🎬 Process Media", type="primary"):
        with st.spinner("Processing media..."):
            media_part = types.Part.from_bytes(data=media_file.getvalue(), mime_type=media_file.type)
            vid_res = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[f"Task: {video_task}. Provide a clean output.", media_part],
            )
            save_user_item(user_id, "Video/Audio AI", media_file.name, vid_res.text, folder="Media Transcripts")
            st.text_area("Output:", vid_res.text, height=220)
            st.download_button("📥 Download Word (.docx)", make_docx(vid_res.text), "Media_Output.docx")

# TAB 4: PRIVATE FOLDERS & CONTACTS
with tab4:
    st.subheader("📁 Your Private Saved Files & Contacts")
    user_records = get_user_items(user_id)
    docs_only = [r for r in user_records if r.get("type") != "Contact"]
    contacts_only = [r for r in user_records if r.get("type") == "Contact"]

    f_col1, f_col2 = st.columns(2)
    with f_col1:
        st.markdown("### 📂 Your Saved Documents")
        if not docs_only:
            st.caption("No saved documents yet.")
        else:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w") as zf:
                for i, doc_item in enumerate(docs_only):
                    fname = f"{doc_item.get('folder')}_{doc_item.get('title')}_{i+1}.txt"
                    zf.writestr(fname, doc_item.get("content", ""))
                    with st.expander(f"📄 {doc_item.get('title')} ({doc_item.get('folder')})"):
                        st.write(doc_item.get("content", "")[:300] + "...")
                        st.download_button(
                            "Download .docx",
                            make_docx(doc_item.get("content", "")),
                            f"Doc_{i+1}.docx",
                            key=f"u_dl_{i}",
                        )
            st.download_button("📦 Download All My Files (.zip)", zip_buf.getvalue(), "My_Workspace.zip", "application/zip")

    with f_col2:
        st.markdown("### 📱 Save Numbers & Share Links")
        c_name = st.text_input("Contact Name")
        c_phone = st.text_input("Phone (with country code, e.g., 919876543210)")
        if st.button("💾 Save Private Contact") and c_name and c_phone:
            save_user_item(user_id, "Contact", c_name, c_phone, folder="Contacts")
            st.success(f"Saved {c_name}!")
            st.rerun()

        msg_text = st.text_area("Message / Form Link to Send:", "Hello, here is your document/form.")
        encoded_msg = urllib.parse.quote(msg_text)

        for c in contacts_only:
            clean_num = "".join(filter(str.isdigit, c.get("content", "")))
            wa_link = f"https://wa.me{clean_num}?text={encoded_msg}"
            st.markdown(f"**{c.get('title')}** ({c.get('content')}) — [📲 Send on WhatsApp]({wa_link})")
