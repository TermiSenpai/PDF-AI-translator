"""
translator_gui.py (JA/EN/ES) — preserva títulos y párrafos
- Títulos: 1 pasada
- Párrafos: línea a línea (separación por '\n'), reconstruyendo el párrafo
"""

import os, io, re, threading
from dataclasses import dataclass
from typing import Dict, List

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# Lazy deps
try:
    import fitz  # PyMuPDF
except Exception:
    fitz = None
try:
    from ebooklib import epub
    from bs4 import BeautifulSoup
except Exception:
    epub = None; BeautifulSoup = None
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Image as RLImage, Spacer, PageBreak
    from reportlab.lib.units import inch
except Exception:
    A4 = None; getSampleStyleSheet=None; SimpleDocTemplate=None
    Paragraph=None; RLImage=None; Spacer=None; PageBreak=None; inch=None
try:
    from PIL import Image
except Exception:
    Image = None
try:
    from langdetect import detect
except Exception:
    detect = None
try:
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
except Exception:
    torch=None; AutoModelForSeq2SeqLM=None; AutoTokenizer=None

# ===== idiomas =====
LANG_MAP: Dict[str, str] = {
    "Japanese": "jpn_Jpan",
    "English":  "eng_Latn",
    "Spanish":  "spa_Latn",
}
ISO1_TO_BCP = {"ja": "jpn_Jpan", "en": "eng_Latn", "es": "spa_Latn"}

@dataclass
class DocumentElement:
    type: str                  # 'heading' | 'paragraph' | 'image' | 'pagebreak'
    content: bytes | str       # str para texto, bytes para imagen
    meta: Dict = None          # p.ej. {"level": 1}

class TranslatorGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PDF/EPUB Translator (NLLB-200) [JA/EN/ES]")
        self.root.geometry("640x360")

        self.file_path_var = tk.StringVar()
        self.detect_lang_var = tk.BooleanVar(value=True)
        self.src_lang_var = tk.StringVar()
        self.tgt_lang_var = tk.StringVar(value="Spanish")

        self._build_widgets()

    # ---------- GUI ----------
    def _build_widgets(self) -> None:
        pad = {"padx": 10, "pady": 5, "sticky": "w"}

        f = ttk.Frame(self.root); f.grid(row=0, column=0, columnspan=3, **pad)
        ttk.Label(f, text="Documento (PDF/EPUB):").grid(row=0, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.file_path_var, width=50).grid(row=0, column=1, sticky="we")
        ttk.Button(f, text="Seleccionar", command=self.select_file).grid(row=0, column=2, sticky="e")

        d = ttk.Frame(self.root); d.grid(row=1, column=0, columnspan=3, **pad)
        ttk.Checkbutton(d, text="Detectar idioma automáticamente (JA/EN/ES)",
                        variable=self.detect_lang_var, command=self._toggle_src_state
        ).grid(row=0, column=0, columnspan=3, sticky="w")

        ttk.Label(d, text="Idioma de origen:").grid(row=1, column=0, sticky="w")
        self.src_lang_combo = ttk.Combobox(d, textvariable=self.src_lang_var,
                                           values=["Japanese","English","Spanish"],
                                           state="disabled", width=32)
        self.src_lang_combo.grid(row=1, column=1, columnspan=2, sticky="w")

        t = ttk.Frame(self.root); t.grid(row=2, column=0, columnspan=3, **pad)
        ttk.Label(t, text="Idioma de salida:").grid(row=0, column=0, sticky="w")
        self.tgt_lang_combo = ttk.Combobox(t, textvariable=self.tgt_lang_var,
                                           values=["Japanese","English","Spanish"], width=32)
        self.tgt_lang_combo.grid(row=0, column=1, columnspan=2, sticky="w")

        p = ttk.Frame(self.root); p.grid(row=3, column=0, columnspan=3, **pad)
        ttk.Label(p, text="Progreso:").grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(p, orient="horizontal", length=430, mode="determinate")
        self.progress.grid(row=0, column=1, sticky="w")

        b = ttk.Frame(self.root); b.grid(row=4, column=0, columnspan=3, **pad)
        ttk.Button(b, text="Traducir", command=self.translate_document).grid(row=0, column=0, pady=10)

    def _toggle_src_state(self) -> None:
        self.src_lang_combo.configure(state="disabled" if self.detect_lang_var.get() else "readonly")

    def select_file(self) -> None:
        fp = filedialog.askopenfilename(
            title="Seleccione un archivo",
            filetypes=(("PDF files","*.pdf"),("EPUB files","*.epub"),("Todos los archivos","*.*"))
        )
        if fp: self.file_path_var.set(fp)

    # ---------- Modelo ----------
    def _load_model(self, src_lang_code: str):
        if torch is None or AutoModelForSeq2SeqLM is None or AutoTokenizer is None:
            raise ImportError("Instale 'torch' y 'transformers'.")
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        tokenizer = AutoTokenizer.from_pretrained("facebook/nllb-200-distilled-600M", src_lang=src_lang_code)
        try: tokenizer.src_lang = src_lang_code
        except Exception: pass
        model = AutoModelForSeq2SeqLM.from_pretrained("facebook/nllb-200-distilled-600M")
        model = model.to(device).half() if device.type=="cuda" else model.to(device)
        model.eval()
        return tokenizer, model, device

    @staticmethod
    def _get_lang_id(tokenizer, lang_code: str) -> int:
        def ok(x): return x is not None and x != getattr(tokenizer, "unk_token_id", None)
        if hasattr(tokenizer, "lang_code_to_id") and getattr(tokenizer, "lang_code_to_id", None):
            return tokenizer.lang_code_to_id[lang_code]
        if hasattr(tokenizer, "get_lang_id"):
            try:
                tid = tokenizer.get_lang_id(lang_code)
                if ok(tid): return tid
            except Exception: pass
        for tok in (f"__{lang_code}__", f"<<{lang_code}>>", lang_code):
            try:
                tid = tokenizer.convert_tokens_to_ids(tok)
                if ok(tid): return tid
            except Exception: pass
        specials = getattr(tokenizer, "additional_special_tokens", None) or []
        special_ids = getattr(tokenizer, "additional_special_tokens_ids", None) or []
        table = {t:i for t,i in zip(specials, special_ids) if t and i is not None}
        for tok in (f"__{lang_code}__", f"<<{lang_code}>>", lang_code):
            if tok in table: return table[tok]
        vocab = getattr(tokenizer, "get_vocab", None)
        if callable(vocab):
            v = vocab()
            for tok in (f"__{lang_code}__", f"<<{lang_code}>>", lang_code):
                if tok in v and ok(v[tok]): return v[tok]
        raise ValueError(f"No se pudo resolver el ID para '{lang_code}'.")

    # ---------- Chunking por tokens ----------
    @staticmethod
    def _split_sentences(text: str) -> List[str]:
        pattern = r'(?<=[\.!?。！？])\s+'
        parts = re.split(pattern, text.replace("\r","").strip())
        return [p.strip() for p in parts if p.strip()]

    @staticmethod
    def _chunk_by_tokens(tokenizer, text: str, max_tokens: int = 480, stride: int = 64) -> List[str]:
        ids = tokenizer(text, return_tensors="pt", add_special_tokens=False)["input_ids"][0]
        n = len(ids)
        if n <= max_tokens:
            return [text]
        sents = TranslatorGUI._split_sentences(text)
        chunks, buf = [], ""
        def fits(buf_text): 
            return len(tokenizer(buf_text, return_tensors="pt", add_special_tokens=False)["input_ids"][0]) <= max_tokens
        for s in sents:
            cand = (buf + " " + s).strip() if buf else s
            if fits(cand):
                buf = cand
            else:
                if buf: chunks.append(buf); buf = s
                else:
                    start = 0
                    while start < n:
                        end = min(start + max_tokens, n)
                        sub_ids = ids[start:end]
                        chunks.append(tokenizer.decode(sub_ids, skip_special_tokens=True))
                        if end == n: break
                        start = max(0, end - stride)
        if buf: chunks.append(buf)
        return chunks

    # ---------- Traducción: línea y párrafo ----------
    def _translate_line(self, text: str, tokenizer, model, device, bos_id: int) -> str:
        if not text.strip():
            return text  # conserva líneas vacías / espacios
        parts = self._chunk_by_tokens(tokenizer, text, max_tokens=480, stride=64)
        out: List[str] = []
        for chunk in parts:
            inputs = tokenizer(chunk, return_tensors="pt", truncation=True).to(device)
            with torch.no_grad():
                tokens = model.generate(
                    **inputs,
                    forced_bos_token_id=bos_id,
                    max_new_tokens=512,
                    num_beams=1,
                    do_sample=False,
                )
            out.append(tokenizer.decode(tokens[0], skip_special_tokens=True))
        return " ".join(out).strip()

    def _translate_paragraph_linewise(self, paragraph: str, tokenizer, model, device, bos_id: int) -> str:
        lines = paragraph.split("\n")  # mantenemos las líneas originales
        translated_lines: List[str] = []
        for ln in lines:
            translated_lines.append(self._translate_line(ln, tokenizer, model, device, bos_id))
        return "\n".join(translated_lines)

    # ---------- Extracción PDF con títulos ----------
    def _extract_pdf(self, file_path: str) -> List[DocumentElement]:
        if fitz is None:
            raise ImportError("Instale 'PyMuPDF' para PDF.")
        doc = fitz.open(file_path)
        elements: List[DocumentElement] = []
        for page in doc:
            elements.append(DocumentElement("pagebreak","",{}))
            data = page.get_text("dict")
            sizes = []
            for b in data.get("blocks", []):
                for l in b.get("lines", []):
                    for s in l.get("spans", []):
                        sizes.append(s.get("size", 0))
            median = sorted(sizes)[len(sizes)//2] if sizes else 12
            heading_threshold = median + 1.5
            for b in data.get("blocks", []):
                block_lines = []
                block_max_size = 0
                for l in b.get("lines", []):
                    line_text = "".join(s.get("text","") for s in l.get("spans", []))
                    if line_text.strip():
                        block_lines.append(line_text.strip())
                        block_max_size = max(block_max_size, max((s.get("size",0) for s in l.get("spans",[])), default=0))
                if not block_lines:
                    continue
                text = "\n".join(block_lines)
                if block_max_size >= heading_threshold and len(text) < 150:
                    elements.append(DocumentElement("heading", text, {"level":1}))
                else:
                    elements.append(DocumentElement("paragraph", text, {}))
            for img in page.get_images(full=True):
                xref = img[0]
                try:
                    base = doc.extract_image(xref)
                    img_bytes = base.get("image")
                    if img_bytes:
                        elements.append(DocumentElement("image", img_bytes, {}))
                except Exception:
                    continue
        return elements

    # ---------- Extracción EPUB con estructura ----------
    def _extract_epub(self, file_path: str) -> List[DocumentElement]:
        if epub is None or BeautifulSoup is None:
            raise ImportError("Instale 'ebooklib' y 'beautifulsoup4' para EPUB.")
        book = epub.read_epub(file_path)
        elements: List[DocumentElement] = []
        href_to_content: Dict[str, bytes] = {}
        for item in book.get_items():
            if item.get_type() == epub.ITEM_IMAGE:
                href_to_content[item.get_name()] = item.get_content()
        for item in book.get_items():
            if item.get_type() == epub.ITEM_DOCUMENT:
                elements.append(DocumentElement("pagebreak","",{}))
                soup = BeautifulSoup(item.get_content(), "html.parser")
                body = soup.body if soup.body else soup
                for node in body.descendants:
                    if isinstance(node, str): continue
                    name = node.name.lower()
                    if name in {"h1","h2"}:
                        txt = node.get_text().strip()
                        if txt: elements.append(DocumentElement("heading", txt, {"level":1 if name=="h1" else 2}))
                    elif name in {"p"}:
                        txt = node.get_text().strip()
                        if txt: elements.append(DocumentElement("paragraph", txt, {}))
                    elif name == "img":
                        src = node.get("src")
                        if not src: continue
                        if src not in href_to_content:
                            for k in href_to_content.keys():
                                if k.endswith(src):
                                    src = k; break
                        if src in href_to_content:
                            elements.append(DocumentElement("image", href_to_content[src], {}))
        return elements

    # ---------- Escritura PDF ----------
    def _write_pdf(self, elements: List[DocumentElement], output_path: str) -> None:
        if SimpleDocTemplate is None or Paragraph is None or RLImage is None:
            raise ImportError("Instale 'reportlab' para generar PDF.")
        doc = SimpleDocTemplate(output_path, pagesize=A4)
        styles = getSampleStyleSheet()
        h_style = ParagraphStyle("Heading1", parent=styles["Heading1"], spaceAfter=8, keepWithNext=True)
        p_style = ParagraphStyle("Body", parent=styles["Normal"], spaceAfter=6, leading=14)

        story: List = []
        first = True
        for el in elements:
            if el.type == "pagebreak":
                if not first: story.append(PageBreak())
                first = False
            elif el.type == "heading":
                text = str(el.content).replace("\n", "<br/>")
                story.append(Paragraph(text, h_style))
            elif el.type == "paragraph":
                text = str(el.content).replace("\n", "<br/>")
                story.append(Paragraph(text, p_style))
            elif el.type == "image":
                try:
                    pil_img = Image.open(io.BytesIO(el.content))  # type: ignore[arg-type]
                    w,h = pil_img.size
                    max_w = A4[0] - 2*inch
                    scale = min(max_w / w, 1.0)
                    story.append(RLImage(io.BytesIO(el.content), width=w*scale, height=h*scale))  # type: ignore[arg-type]
                    story.append(Spacer(1, 0.15*inch))
                except Exception:
                    continue
        if not story:
            story.append(Paragraph("Sin contenido.", styles["Normal"]))
        doc.build(story)

    # ---------- Flujo principal ----------
    def translate_document(self) -> None:
        file_path = self.file_path_var.get()
        if not file_path or not os.path.isfile(file_path):
            messagebox.showerror("Error","Seleccione un archivo válido (PDF/EPUB)."); return
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in {".pdf",".epub"}:
            messagebox.showerror("Error","Tipo de archivo no compatible."); return

        # idioma origen
        if self.detect_lang_var.get():
            if detect is None:
                messagebox.showerror("Error","Instale 'langdetect' o desactive autodetección."); return
            try:
                sample = (self._extract_pdf(file_path) if ext==".pdf" else self._extract_epub(file_path))[:60]
                sample_text = " ".join(el.content for el in sample if el.type in {"heading","paragraph"})[:1200]
                if not sample_text.strip(): raise ValueError("No hay texto para detectar el idioma.")
                iso1 = detect(sample_text)
                src_lang_code = ISO1_TO_BCP.get(iso1)
                if not src_lang_code: raise ValueError("Solo autodetección JA/EN/ES.")
            except Exception as ex:
                m = str(ex); self.root.after(0, lambda mm=m: messagebox.showerror("Error de detección", mm)); return
        else:
            src_name = self.src_lang_var.get()
            if src_name not in LANG_MAP:
                messagebox.showerror("Error","Seleccione origen (Japanese/English/Spanish)."); return
            src_lang_code = LANG_MAP[src_name]

        tgt_name = self.tgt_lang_var.get()
        if tgt_name not in LANG_MAP:
            messagebox.showerror("Error","Seleccione salida (Japanese/English/Spanish)."); return
        tgt_lang_code = LANG_MAP[tgt_name]

        threading.Thread(target=self._do_translate,
                         args=(file_path, ext, src_lang_code, tgt_lang_code), daemon=True).start()

    def _set_progress(self, value: int, maximum: int | None = None) -> None:
        def _apply():
            if maximum is not None: self.progress.configure(maximum=maximum)
            self.progress["value"] = value
        self.root.after(0, _apply)

    def _do_translate(self, file_path: str, ext: str, src: str, tgt: str) -> None:
        try:
            elements = self._extract_pdf(file_path) if ext==".pdf" else self._extract_epub(file_path)
            total = sum(1 for el in elements if el.type in {"heading","paragraph"})
            if total == 0:
                self.root.after(0, lambda: messagebox.showinfo("Sin texto","No hay texto para traducir.")); return
            self._set_progress(0, total)

            tokenizer, model, device = self._load_model(src)
            bos_id = self._get_lang_id(tokenizer, tgt)

            out: List[DocumentElement] = []
            done = 0
            for el in elements:
                if el.type == "heading":
                    txt = self._translate_line(str(el.content), tokenizer, model, device, bos_id)
                    out.append(DocumentElement(el.type, txt, el.meta))
                    done += 1; self._set_progress(done)
                elif el.type == "paragraph":
                    txt = self._translate_paragraph_linewise(str(el.content), tokenizer, model, device, bos_id)
                    out.append(DocumentElement(el.type, txt, el.meta))
                    done += 1; self._set_progress(done)
                else:
                    out.append(el)

            out_path = f"{os.path.splitext(file_path)[0]}_translated.pdf"
            self._write_pdf(out, out_path)
            self.root.after(0, lambda p=out_path: messagebox.showinfo("Completado", f"Traducción finalizada.\n{p}"))
        except Exception as ex:
            m = str(ex); self.root.after(0, lambda mm=m: messagebox.showerror("Error", mm))

def main() -> None:
    root = tk.Tk()
    app = TranslatorGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
