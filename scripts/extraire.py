"""Extraction locale des textes, en conservant les repères de structure."""

import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from commun import ROOT, clean

PDF_ARTIFACT = re.compile(r"^\s*(?:ARTICLE|ART\.|CHAPITRE|TITRE|SOUS-SECTION|SECTION|LIVRE|PARTIE|ANNEXE)\b.{0,165}$", re.I)
CONTENT = ('main article', 'article', 'main', '[role="main"]', '#main-content', '#content', '.entry-content', 'body')
XML_BLOCKS = {"p", "h", "tr", "table-row"}
HTML_PARAS = {"article", "aside", "blockquote", "div", "figure", "figcaption", "main", "p", "section", "header", "footer"}


def command(binary, *args, timeout=60):
    executable = shutil.which(binary)
    if executable is None:
        raise RuntimeError(f"Outil indisponible: {binary}")
    process = subprocess.run([executable, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if process.returncode:
        details = process.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"{binary}: {details[:500] or process.returncode}")
    return process.stdout.decode("utf-8", "replace"), process.stderr.decode("utf-8", "replace")


def scan_page(path, page, lang):
    with tempfile.TemporaryDirectory(prefix="dira_ocr_") as folder:
        prefix = Path(folder) / "page"
        command("pdftoppm", "-f", page, "-l", page, "-r", 170, "-gray", "-singlefile", "-png", path, prefix, timeout=25)
        output, _ = command("tesseract", prefix.with_suffix(".png"), "stdout", "-l", lang, timeout=50)
        return output.rstrip()


def pdf_text(path, ocr_pages=0, lang="fra+eng"):
    info, warnings = command("pdfinfo", path)
    matched = re.search(r"^Pages:\s+(\d+)", info, flags=re.M)
    if not matched or int(matched.group(1)) < 1:
        raise RuntimeError("Nombre de pages PDF illisible")
    page_count = int(matched.group(1))
    text, warnings_text = command("pdftotext", "-layout", "-enc", "UTF-8", path, "-", timeout=120)
    pages = text.split("\f")
    if len(pages) > page_count and not pages[-1].strip():
        pages.pop()
    pages = (pages + [""] * page_count)[:page_count]
    sections = []
    scanned = 0
    missing = []
    ocr_failures = []
    for page_number, page in enumerate(pages, 1):
        if sum(ch.isalpha() for ch in page) < 16:
            if scanned < ocr_pages:
                scanned += 1
                try:
                    page = scan_page(path, page_number, lang) or page
                except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
                    ocr_failures.append(f"p. {page_number}: {error}")
            if sum(ch.isalpha() for ch in page) < 16:
                missing.append(page_number)
        lines = []
        for line in page.splitlines():
            if PDF_ARTIFACT.fullmatch(line):
                lines.append("\n### " + line.strip() + "\n")
            else:
                lines.append(line.rstrip())
        sections.append(f"<!-- page: {page_number} -->\n\n" + "\n".join(lines).rstrip())
    return {
        "markdown": "\n\n".join(sections) + "\n",
        "preview": "\n".join(pages[:4])[:30000],
        "nombre_pages": page_count,
        "pages_sans_texte": missing,
        "pages_ocr_tentees": scanned,
        "avertissement_extraction": clean(" ".join((warnings, warnings_text, *ocr_failures)))[:650] or None,
        "integrite": "ouvert_pdfinfo",
    }


def html_node(node, base_url=""):
    from urllib.parse import urljoin, urlsplit

    if isinstance(node, Comment):
        return ""
    if isinstance(node, NavigableString):
        return re.sub(r"\s+", " ", str(node))
    if not isinstance(node, Tag):
        return ""
    name = node.name.lower()
    if name in {"script", "style", "template", "form", "nav", "noscript", "button", "svg"}:
        return ""
    if name == "pre":
        return "\n\n```\n" + node.get_text() + "\n```\n\n"
    if name == "table":
        rows = []
        for row in node.find_all("tr"):
            if row.find_parent("table") is not node:
                continue
            cells = [clean("".join(html_node(part, base_url) for part in item.children)).replace("|", r"\|")
                     for item in row.find_all(["td", "th"], recursive=False)]
            if cells:
                rows.append(cells)
        return markdown_table(rows)
    text = "".join(html_node(child, base_url) for child in node.children)
    if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        return "\n\n" + "#" * int(name[1]) + " " + text.strip() + "\n\n"
    if name == "br":
        return "  \n"
    if name in HTML_PARAS:
        return "\n\n" + text.strip() + "\n\n"
    if name == "li":
        siblings = node.find_previous_siblings("li")
        start = str(node.parent.get("start", "1"))
        number = int(start) if re.fullmatch(r"-?\d+", start) else 1
        prefix = f"{number + len(siblings)}." if node.parent.name == "ol" else "-"
        return "\n" + prefix + " " + text.strip()
    if name in {"ul", "ol", "dl"}:
        return "\n" + text.strip() + "\n"
    if name == "a" and text.strip():
        href = node.get("href", "")
        try:
            target = urljoin(base_url, href) if href and not href.startswith("#") else href
            if target and urlsplit(target).scheme in {"", "http", "https", "mailto"}:
                target = target.replace(" ", "%20").replace(">", "%3E")
                return f"[{text.strip()}](<{target}>)"
        except ValueError:
            pass
    if name == "a" and not text.strip():
        anchor = node.get("id") or node.get("name") or ""
        if re.fullmatch(r"[\w:.-]+", anchor):
            return f'<a id="{anchor}"></a>'
    if name in {"strong", "b"} and text.strip():
        return f"**{text.strip()}**"
    if name in {"em", "i"} and text.strip():
        return f"*{text.strip()}*"
    if name in {"sup", "sub"} and text.strip():
        return f"<{name}>{text.strip()}</{name}>"
    if name == "img":
        return clean(node.get("alt"))
    return text


def markdown_table(rows):
    if not rows:
        return ""
    width = max(map(len, rows))
    formatted = ["| " + " | ".join(line + [""] * (width - len(line))) + " |" for line in rows]
    formatted.insert(1, "| " + " | ".join(["---"] * width) + " |")
    return "\n\n" + "\n".join(formatted) + "\n\n"


def html_text(path, selector=None, base_url=""):
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    candidates = [selector] if selector else CONTENT
    main = None
    for rule in candidates:
        main = soup.select_one(rule)
        if main:
            break
    if main is None:
        raise RuntimeError("Section de texte HTML absente")
    for element in main.select("script, style, form, nav, noscript, template, svg"):
        element.decompose()
    heading = main.find(["h1", "h2"])
    markdown = re.sub(r"\n{3,}", "\n\n", html_node(main, base_url)).strip()
    return {
        "markdown": markdown + "\n",
        "preview": main.get_text("\n", strip=True)[:30000],
        "titre_extrait": clean(heading.get_text(" ", strip=True)) if heading else None,
        "integrite": "parse_html",
    }


def local_tag(element):
    return element.tag.rsplit("}", 1)[-1]


def xml_text(element, fmt):
    if fmt == "docx":
        pieces = []
        for item in element.iter():
            name = local_tag(item)
            if name == "t":
                pieces.append(item.text or "")
            elif name == "tab":
                pieces.append("\t")
            elif name in {"br", "cr"}:
                pieces.append("\n")
        return "".join(pieces)
    return "".join(element.itertext()).strip()


def xml_document(path, fmt):
    xml_name = "word/document.xml" if fmt == "docx" else "content.xml"
    with zipfile.ZipFile(path) as zipped:
        tree = ElementTree.fromstring(zipped.read(xml_name))
    content = []
    if fmt == "ods":
        for table in (item for item in tree.iter() if local_tag(item) == "table"):
            title = next((value for key, value in table.attrib.items() if key.endswith("}name")), "")
            content.append("## " + title)
            for row in (item for item in table if local_tag(item) == "table-row"):
                values = [xml_text(cell, fmt) for cell in row if local_tag(cell) == "table-cell"]
                if any(values):
                    content.append("\t".join(values))
    else:
        def walk(element):
            name = local_tag(element)
            if name in XML_BLOCKS:
                if name in {"tr", "table-row"}:
                    text = "\t".join(xml_text(cell, fmt) for cell in element if local_tag(cell) in {"tc", "table-cell"})
                else:
                    text = xml_text(element, fmt)
                if text:
                    is_heading = name == "h" or bool(PDF_ARTIFACT.fullmatch(text))
                    is_heading |= any(local_tag(child) == "pStyle" and any(re.match(r"(?i)(?:heading|titre)[0-9 ]*", value) for value in child.attrib.values()) for child in element.iter())
                    content.append(("### " if is_heading else "") + text)
                return
            for child in element:
                walk(child)
        walk(tree)
    return "\n\n".join(content)


def spreadsheet(path):
    import openpyxl

    book = openpyxl.load_workbook(path, read_only=True, data_only=False)
    lines = []
    try:
        for sheet in book.worksheets:
            lines.append(f"## {sheet.title}")
            for row in sheet.values:
                cells = [str(item).replace("\t", " ") if item is not None else "" for item in row]
                if any(cells):
                    lines.append("\t".join(cells).rstrip())
            lines.append("")
    finally:
        book.close()
    return "\n".join(lines)


def office_text(path, fmt):
    if fmt == "doc" and shutil.which("antiword"):
        text, warnings = command("antiword", "-m", "UTF-8.txt", path, timeout=35)
        return {"markdown": text, "preview": text[:30000], "integrite": "format_ouvert",
                "avertissement_extraction": clean(warnings)[:500] or None}
    if fmt in {"doc", "xls"}:
        conversion = "docx" if fmt == "doc" else "xlsx"
        with tempfile.TemporaryDirectory(prefix="dira_office_") as scratch:
            folder = Path(scratch)
            command("libreoffice", f"-env:UserInstallation={(folder / 'profile').as_uri()}", "--headless",
                    "--convert-to", conversion, "--outdir", folder, path, timeout=80)
            return office_text(folder / (path.stem + "." + conversion), conversion)
    if fmt in {"docx", "odt", "ods"}:
        text = xml_document(path, fmt)
    elif fmt == "xlsx":
        text = spreadsheet(path)
    else:
        with path.open(encoding="utf-8-sig", errors="replace") as file:
            text = file.read()
    return {"markdown": text + "\n", "preview": text[:30000], "integrite": "format_ouvert"}


def extract(path, fmt, entry, ocr_pages=0):
    if fmt == "pdf":
        return pdf_text(path, ocr_pages=ocr_pages)
    if fmt == "html":
        return html_text(path, entry.get("html_selector"), entry.get("url", ""))
    return office_text(path, fmt)


def write_text_variant(relative, fmt, markdown):
    original = ROOT / relative
    if fmt == "html":
        destination = original.with_suffix(".md")
    else:
        destination = ROOT / "metadata" / "textes" / Path(relative).with_suffix(f".{fmt}.md")
    destination.parent.mkdir(exist_ok=True, parents=True)
    temp = destination.with_name(destination.name + ".tmp")
    temp.write_text(markdown, encoding="utf-8")
    temp.replace(destination)
    return str(destination.relative_to(ROOT))
