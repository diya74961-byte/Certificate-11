import streamlit as st
import hashlib
import json
import time
from dataclasses import dataclass
from typing import List, Dict, Any
import os
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, Frame, Image
from io import BytesIO
from datetime import datetime

@dataclass
class CertificateTx:
    student_name: str
    branch: str
    university: str
    issued_at: float
    issuer: str = "University Office"
    uid: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "student_name": self.student_name,
            "branch": self.branch,
            "university": self.university,
            "issued_at": self.issued_at,
            "issuer": self.issuer,
            "uid": self.uid,
        }

class Block:
    def __init__(self, index: int, transactions: List[CertificateTx], timestamp: float, previous_hash: str = ""):
        self.index = index
        self.transactions = transactions
        self.timestamp = timestamp
        self.previous_hash = previous_hash
        self.nonce = 0
        self.hash = self.calculate_hash()

    def calculate_hash(self) -> str:
        tx_str = json.dumps([tx.to_dict() for tx in self.transactions], sort_keys=True)
        to_hash = f"{self.index}{self.previous_hash}{self.timestamp}{tx_str}{self.nonce}"
        return hashlib.sha256(to_hash.encode()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "transactions": [tx.to_dict() for tx in self.transactions],
            "timestamp": self.timestamp,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
            "hash": self.hash,
        }

class Blockchain:
    def __init__(self):
        self.chain: List[Block] = []
        self.create_genesis_block()

    def create_genesis_block(self):
        if len(self.chain) == 0:
            genesis = Block(0, [], time.time(), "0")
            genesis.hash = genesis.calculate_hash()
            self.chain.append(genesis)

    @property
    def latest_block(self) -> Block:
        return self.chain[-1]

    def add_certificate_and_create_block(self, tx: CertificateTx) -> Block:
        raw_id = f"{tx.student_name}{tx.branch}{tx.university}{tx.issued_at}"
        tx.uid = hashlib.sha256(raw_id.encode()).hexdigest()[:10]  # short UID (10 chars)
        new_block = Block(self.latest_block.index + 1, [tx], time.time(), self.latest_block.hash)
        new_block.hash = new_block.calculate_hash()
        self.chain.append(new_block)
        return new_block

    def is_chain_valid(self) -> bool:
        for i in range(1, len(self.chain)):
            current = self.chain[i]
            previous = self.chain[i - 1]
            if current.hash != current.calculate_hash():
                return False
            if current.previous_hash != previous.hash:
                return False
        return True

    def find_by_name(self, name_query: str) -> List[Dict[str, Any]]:
        results = []
        for block in self.chain:
            for tx in block.transactions:
                if name_query.strip().lower() == tx.student_name.lower():
                    results.append(self._make_result(block, tx))
        return results

    def find_by_uid(self, uid: str) -> List[Dict[str, Any]]:
        results = []
        for block in self.chain:
            for tx in block.transactions:
                if tx.uid == uid.strip():
                    results.append(self._make_result(block, tx))
        return results

    def _make_result(self, block: Block, tx: CertificateTx) -> Dict[str, Any]:
        return {
            "block_index": block.index,
            "block_hash": block.hash,
            "previous_hash": block.previous_hash,
            "timestamp": block.timestamp,
            "transaction": tx.to_dict(),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {"chain": [b.to_dict() for b in self.chain]}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]):
        bc = cls()
        bc.chain = []
        for bdata in data.get("chain", []):
            txs = [CertificateTx(**tx) for tx in bdata.get("transactions", [])]
            block = Block(bdata["index"], txs, bdata["timestamp"], bdata["previous_hash"])
            block.nonce = bdata.get("nonce", 0)
            block.hash = bdata.get("hash", block.calculate_hash())
            bc.chain.append(block)
        return bc

STORAGE_FILE = "blockchain_data.json"

def save_blockchain(bc: Blockchain, filename: str = STORAGE_FILE):
    with open(filename, "w") as f:
        json.dump(bc.to_dict(), f, indent=2)

def load_blockchain(filename: str = STORAGE_FILE) -> Blockchain:
    if os.path.exists(filename):
        with open(filename, "r") as f:
            data = json.load(f)
            return Blockchain.from_dict(data)
    return Blockchain()

# ---------------------------
# PDF generation (ReportLab)
# ---------------------------
def generate_certificate_pdf(tx: CertificateTx) -> bytes:
    """
    Generates a landscape A4 certificate PDF and returns bytes.
    """
    buffer = BytesIO()
    width, height = landscape(A4)

    c = canvas.Canvas(buffer, pagesize=(width, height))

    # Background and border
    margin = 20 * mm
    c.setFillColor(colors.whitesmoke)
    c.rect(0, 0, width, height, fill=1)
    c.setStrokeColor(colors.HexColor("#0B3D91"))
    c.setLineWidth(4)
    c.rect(margin/2, margin/2, width - margin, height - margin, fill=0)

    # Title
    c.setFont("Helvetica-Bold", 30)
    c.setFillColor(colors.HexColor("#0B3D91"))
    c.drawCentredString(width/2, height - 40 * mm, tx.university)

    # Subtitle
    c.setFont("Helvetica", 14)
    c.setFillColor(colors.black)
    c.drawCentredString(width/2, height - 50 * mm, "Certificate of Completion")

    # Main body - student name
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(width/2, height - 80 * mm, tx.student_name)

    # Details (branch and text)
    c.setFont("Helvetica", 14)
    text = f"has successfully completed the requirements for the program in {tx.branch}."
    c.drawCentredString(width/2, height - 92 * mm, text)

    # Issuer, date, UID
    date_str = datetime.fromtimestamp(tx.issued_at).strftime("%B %d, %Y")
    c.setFont("Helvetica", 12)
    c.drawString(margin + 20 * mm, margin + 30 * mm, f"Issuer: {tx.issuer}")
    c.drawString(margin + 20 * mm, margin + 20 * mm, f"Date: {date_str}")
    c.drawString(margin + 20 * mm, margin + 10 * mm, f"Certificate UID: {tx.uid}")

    # Signature line (right side)
    sig_x = width - margin - 80 * mm
    sig_y = margin + 25 * mm
    c.line(sig_x, sig_y, sig_x + 60 * mm, sig_y)
    c.setFont("Helvetica", 12)
    c.drawString(sig_x, sig_y - 8, "Registrar / Authorized Signatory")

    # Footer small text
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.gray)
    footer = "This certificate's authenticity can be verified using the UID on the issuing authority's verification portal."
    c.drawCentredString(width/2, margin / 1.5, footer)

    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.read()

# ---------------------------
# Streamlit UI
# ---------------------------
st.set_page_config(page_title="Certificate Blockchain with PDF", layout="wide")
st.title("🎓 Certificate Issuance (PDF enabled)")
st.markdown("Issue official-looking certificates and download them as PDF. Each certificate gets a UID and is stored on the internal blockchain.")

if "blockchain" not in st.session_state:
    try:
        st.session_state.blockchain = load_blockchain()
        if os.path.exists(STORAGE_FILE):
            st.success("Loaded blockchain from disk.")
        else:
            st.info("Initialized new blockchain (genesis block created).")
    except Exception as e:
        st.session_state.blockchain = Blockchain()
        st.error(f"Failed to load blockchain file: {e}")

bc: Blockchain = st.session_state.blockchain

with st.sidebar:
    st.header("Controls")
    if st.button("Save blockchain to disk"):
        save_blockchain(bc)
        st.success(f"Blockchain saved to {STORAGE_FILE}.")
    if st.button("Validate chain"):
        valid = bc.is_chain_valid()
        st.success("Chain is valid ✅" if valid else "Chain is INVALID ❌")
    if st.button("Reset blockchain (clear file & memory)"):
        if os.path.exists(STORAGE_FILE):
            os.remove(STORAGE_FILE)
        st.session_state.blockchain = Blockchain()
        st.experimental_rerun()

col1, col2 = st.columns([2, 3])

with col1:
    st.subheader("Issue a certificate")
    with st.form("issue_form"):
        student_name = st.text_input("Student full name", max_chars=100)
        branch = st.text_input("Branch / Department", max_chars=100)
        university = st.text_input("University / Institute", value="Your University")
        issuer = st.text_input("Issuer (office or person)", value="University Office")
        submitted = st.form_submit_button("Issue certificate and generate PDF")

    if submitted:
        if not student_name.strip() or not branch.strip() or not university.strip():
            st.error("Please fill student name, branch, and university.")
        else:
            tx = CertificateTx(student_name=student_name.strip(), branch=branch.strip(), university=university.strip(), issued_at=time.time(), issuer=issuer.strip())
            new_block = bc.add_certificate_and_create_block(tx)
            save_blockchain(bc)
            st.success(f"Certificate issued in Block #{new_block.index} — UID: `{tx.uid}`")

            # generate PDF
            pdf_bytes = generate_certificate_pdf(tx)
            filename = f"certificate_{tx.uid}.pdf"
            st.download_button("Download Certificate PDF", data=pdf_bytes, file_name=filename, mime='application/pdf')
            st.info("Keep your UID safe — it's required for reliable verification.")

    st.markdown("---")
    st.subheader("Search / Verify certificate")
    search_mode = st.radio("Search by:", ["UID", "Student Name (exact match)"])
    query = st.text_input("Enter search value")
    if st.button("Search"):
        if not query.strip():
            st.error("Enter a search value.")
        else:
            if search_mode == "UID":
                results = bc.find_by_uid(query)
            else:
                results = bc.find_by_name(query)
            if not results:
                st.warning("No certificates found.")
            else:
                st.success(f"Found {len(results)} certificate(s).")
                for r in results:
                    with st.expander(f"Block {r['block_index']} — UID: {r['transaction']['uid']} — {r['transaction']['student_name']}"):
                        st.json(r)
                        # offer PDF download for found certificate
                        txd = r['transaction']
                        # create a CertificateTx object to pass to PDF generator
                        tx_obj = CertificateTx(
                            student_name=txd['student_name'],
                            branch=txd['branch'],
                            university=txd['university'],
                            issued_at=txd['issued_at'],
                            issuer=txd.get('issuer', 'University Office'),
                            uid=txd['uid']
                        )
                        pdf_bytes = generate_certificate_pdf(tx_obj)
                        btn_label = f"Download PDF for UID {tx_obj.uid}"
                        st.download_button(btn_label, data=pdf_bytes, file_name=f"certificate_{tx_obj.uid}.pdf", mime='application/pdf')

with col2:
    st.subheader("Blockchain Explorer")
    st.write(f"Chain length: **{len(bc.chain)}**")

    for block in reversed(bc.chain):
        with st.expander(f"Block #{block.index} — Hash: {block.hash[:12]}... — Tx: {len(block.transactions)}"):
            st.write(f"**Index:** {block.index}")
            st.write(f"**Timestamp:** {time.ctime(block.timestamp)}")
            st.write(f"**Previous hash:** {block.previous_hash}")
            st.write("**Certificates:**")
            if block.transactions:
                for tx in block.transactions:
                    st.markdown(f"- **{tx.student_name}** — {tx.branch} — {tx.university} — Issuer: {tx.issuer} — UID: `{tx.uid}` — Issued at: {time.ctime(tx.issued_at)}")
            else:
                st.info("No certificates in this block (genesis).")

    st.markdown("---")
    st.subheader("Download / Export")
    bc_json = json.dumps(bc.to_dict(), indent=2)
    st.download_button("Download blockchain JSON", data=bc_json, file_name="blockchain_data.json", mime="application/json")

st.markdown("---")
st.caption("Each certificate has a unique UID. Use the generated PDF as an official-looking certificate. The UID is the authoritative verification key.")
save_blockchain(bc)
