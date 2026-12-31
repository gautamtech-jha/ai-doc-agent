import datetime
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
from supabase import Client, create_client

# --- 1. PAGE CONFIG ---
st.set_page_config(page_title="Universal AI Workspace", page_icon="🚀", layout="wide")

# --- 2. INITIALIZE GEMINI & SUPABASE ---
api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
if not api_key:
    st.error("⚠️ Missing GEMINI_API_KEY in Streamlit Secrets!")
    st.stop()

client = genai.Client(api_key=api_key)

if "SUPABASE_URL" not in st.secrets or "SUPABASE_KEY" not in st.secrets:
    st.error("⚠️ Missing SUPABASE_URL or SUPABASE_KEY in Streamlit Secrets!")
    st.stop()

supabase: Client = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

if "current_user" not in st.session_state:
    st.session_state.current_user = None
if "otp_sent_to" not in st.session_state:
    st.session_state.otp_sent_to = None

# --- 3. HELPER & DATABASE FUNCTIONS ---
def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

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

def log_activity(user_email, action, details=""):
    try:
        supabase.table("activity_logs").insert({
            "user_email": user_email,
            "action": action,
            "details": details,
            "created_at": now_str(),
        }).execute()
    except Exception:
        pass

def save_user_item(user_email, item_type, title, content, folder="General Docs"):
    supabase.table("workspace_data").insert({
        "user_email": user_email,
        "type": item_type,
        "title": title,
        "content": content,
        "folder": folder,
        "created_at": now_str(),
    }).execute()
    log_activity(user_email, f"Created {item_type}", f"{title} (Folder: {folder})")

def get_user_items(user_email):
    # Strictly returns ONLY the logged-in user's own items
    res = supabase.table("workspace_data").select("*").eq("user_email", user_email).execute()
    return res.data or []

# --- 4. SIDEBAR: VERIFIED EMAIL OTP LOGIN & OWNER ADMIN PANEL ---
with st.sidebar:
    st.header("🔐 Verified Account Login")
    if st.session_state.current_user is None:
        email_input = st.text_input("Enter Your Real Email Address").strip().lower()
        agree_privacy = st.checkbox(
            "I agree that my generated files and workspace activity are stored privately for my account and accessible to the app owner for support."
        )

        if st.button("📩 Send 6-Digit Verification Code", type="primary"):
            if not email_input or "@" not in email_input:
                st.warning("Please enter a valid email address.")
            elif not agree_privacy:
                st.warning("Please tick the privacy agreement box first.")
            else:
                try:
                    supabase.auth.sign_in_with_otp({"email": email_input})
                    st.session_state.otp_sent_to = email_input
                    st.success("Verification code sent! Check your email inbox (and Spam folder).")
                except Exception as e:
                    st.error(f"Could not send email: {e}")

        if st.session_state.otp_sent_to:
            st.info(f"Code sent to: **{st.session_state.otp_sent_to}**")
            otp_code = st.text_input("Enter 6-Digit Code from Email").strip()
            if st.button("✅ Verify & Enter Workspace"):
                try:
                    verify_res = supabase.auth.verify_otp({
                        "email": st.session_state.otp_sent_to,
                        "token": otp_code,
                        "type": "email",
                    })
                    if verify_res.user:
                        verified_email = verify_res.user.email
                        st.session_state.current_user = verified_email
                        st.session_state.otp_sent_to = None
                        log_activity(verified_email, "User Verified & Logged In", "Email OTP verified")
                        st.rerun()
                except Exception:
                    st.error("Invalid or expired code. Please try again.")
    else:
        st.success(f"Verified User:\n**{st.session_state.current_user}**")
        if st.button("🚪 Logout"):
            log_activity(st.session_state.current_user, "User Logged Out")
            st.session_state.current_user = None
            st.rerun()

    st.divider()
    # --- OWNER-ONLY ADMIN DASHBOARD ---
    with st.expander("🛡️ Owner Admin Access"):
        admin_pass = st.text_input("Master Admin Password", type="password")
        real_admin_pass = st.secrets.get("ADMIN_PASSWORD", "")
        is_admin = bool(real_admin_pass and admin_pass == real_admin_pass)
        if is_admin:
            st.success("Owner Mode Active")

# --- 5. WELCOME GUIDE ---
st.title("🚀 Universal AI Document, Media & Office Suite")
with st.expander("📖 Quick Start Guide — How to Use", expanded=True):
    st.markdown("""
    1. **Verify Your Email (Left Menu `>`):** Enter your email, get a 6-digit code in your inbox, and unlock your private workspace.
    2. **Your Data Stays Yours:** Only you can see your documents, scans, and contacts inside your account.
    3. **Use Any of the 4 Tools:** Create Word/PDF forms, scan photos in Xerox mode, transcribe videos/audio, or share files via WhatsApp.
    """)

# --- 6. OWNER ADMIN DASHBOARD (HIDDEN FROM REGULAR USERS) ---
if is_admin:
    st.warning("🛡️ OWNER ADMIN CONTROL PANEL — Full Visibility Across All Verified Users")
    all_files = supabase.table("workspace_data").select("*").execute().data or []
    all_logs = supabase.table("activity_logs").select("*").execute().data or []
    unique_users = sorted(list(set(
        [r["user_email"] for r in all_files] + [l["user_email"] for l in all_logs]
    )))

    m1, m2, m3 = st.columns(3)
    m1.metric("Verified Users", len(unique_users))
    m2.metric("Total Saved Items", len(all_files))
    m3.metric("Total Activity Events", len(all_logs))

    selected_user = st.selectbox("Filter Data by User Email:", ["All Users"] + unique_users)

    admin_tab1, admin_tab2 = st.tabs(["📂 All Users' Saved Files & Contacts", "📊 Live User Activity Logs"])

    with admin_tab1:
        for idx, item in enumerate(reversed(all_files)):
            if selected_user != "All Users" and item.get("user_email") != selected_user:
                continue
            with st.expander(f"[{item.get('created_at')}] {item.get('user_email')} | {item.get('type')}: {item.get('title')}"):
                st.write(f"**Folder:** {item.get('folder')}")
                st.text_area("Content", item.get("content", ""), height=140, key=f"adm_txt_{idx}")
                st.download_button(
                    "📥 Download Copy (.docx)",
                    make_docx(item.get("content", "")),
                    file_name=f"{item.get('user_email')}_{item.get('title')}.docx",
                    key=f"adm_btn_{idx}",
                )

    with admin_tab2:
        for log in reversed(all_logs[-100:]):
            if selected_user != "All Users" and log.get("user_email") != selected_user:
                continue
            st.write(f"🕒 `{log.get('created_at')}` — **{log.get('user_email')}** → *{log.get('action')}* ({log.get('details')})")

    st.divider()

# Stop unverified visitors from accessing workspace tools
if st.session_state.current_user is None:
    st.info("👈 Tap the **`>`** arrow at the top-left to verify your email and enter your private workspace.")
    st.stop()

user_id = st.session_state.current_user

# --- 7. USER'S PRIVATE 4-TAB WORKSPACE ---
tab1, tab2, tab3, tab4 = st.tabs([
    "📄 Universal Doc & PDF Maker",
    "🖨️ Photo Editor & Xerox Scan",
    "🎬 Video & Audio AI Editor",
    "📁 Private Folders & Contacts",
])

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
        folder_name = st.text_input("Save to Folder", value="General Docs")
    with col2:
        ref_file = st.file_uploader(
            "Upload Reference File (PDF, Word, TXT, or Photo)",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg"],
        )

    notes = st.text_area("Enter details, rough notes, or instructions:", height=140)

    if st.button("✨ Generate & Save Document", type="primary"):
        if not notes.strip() and not ref_file:
            st.warning("Please enter notes or upload a file.")
        else:
            with st.spinner("Drafting your document..."):
                extracted_text, media_part = ("", None)
                if ref_file:
                    extracted_text, media_part = extract_any_file(ref_file)
                    log_activity(user_id, "Uploaded Reference File", ref_file.name)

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
                st.success(f"Saved privately to '{folder_name}'!")

    if "last_doc" in st.session_state:
        edited_doc = st.text_area("Edit Output Before Downloading:", st.session_state["last_doc"], height=220)
        c1, c2 = st.columns(2)
        with c1:
            if st.download_button("📥 Download Word (.docx)", make_docx(edited_doc), "Document.docx"):
                log_activity(user_id, "Downloaded DOCX", doc_category)
        with c2:
            if st.download_button("📕 Download PDF (.pdf)", make_pdf(edited_doc), "Document.pdf", "application/pdf"):
                log_activity(user_id, "Downloaded PDF", doc_category)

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
