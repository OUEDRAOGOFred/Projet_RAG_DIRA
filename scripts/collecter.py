#!/usr/bin/env python3
"""Collecte HTTP publique, avec file d'attente SQLite et conservation des originaux."""

import argparse
import hashlib
import json
import logging
import re
import sqlite3
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from commun import (
    DOMAINS, EXCLUDED, FORMAT_SUFFIXES, LEGAL, NAV, ROOT, classify, clean,
    domain_matches, fold, now, slug, source_title, text_title,
)

AGENT = "DiraDocumentaire/1.0 (collecte documentaire institutionnelle)"
STATE_FILE = ROOT / "metadata" / "collecte_unifiee.sqlite"
LINK_SELECTOR = 'a[href], iframe[src], embed[src], object[data], [data-href]'
CONTENT_SELECTOR = 'main, [role="main"], #content, #main-content, article'
CIMA_HOST = "cima-afrique.org"
CIMA_DETAIL = re.compile(r"^/document/[^/]+/?$")
CIMA_TEXT_TYPE = re.compile(r"^(Bulletin officiel|Décision|Règlement|Circulaire|Avis|Communiqué)", re.I)
DOC_URL = re.compile(r"(?i)(?:/documents/[^/?]+/(?:visualiser|telecharger)|/(?:download|telecharger|fichier|attachment)(?:/|\?|$)|[?&](?:file|attachment|download)=)")
BLOCKED = re.compile(r"(?i)(?:just a moment|access denied|attention required|captcha required|verify you are human|checking your browser|site en maintenance)")
SUPPORTED_MIME = {
    "application/pdf": "pdf",
    "application/msword": "doc",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.oasis.opendocument.text": "odt",
    "application/vnd.oasis.opendocument.spreadsheet": "ods",
    "text/csv": "csv",
}

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS seeds (
    url TEXT NOT NULL, institution TEXT NOT NULL, data TEXT NOT NULL,
    PRIMARY KEY (url, institution)
);
CREATE TABLE IF NOT EXISTS jobs (
    url TEXT PRIMARY KEY, kind TEXT NOT NULL, priority INTEGER NOT NULL,
    depth INTEGER NOT NULL, data TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
    etag TEXT, modified TEXT, visited TEXT, last_url TEXT, detail TEXT
);
CREATE INDEX IF NOT EXISTS queue ON jobs (state, priority, depth);
CREATE TABLE IF NOT EXISTS paths (
    sha TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE, format TEXT NOT NULL,
    bytes INTEGER NOT NULL, date_telechargement TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    sha TEXT NOT NULL REFERENCES paths(sha), url TEXT NOT NULL REFERENCES jobs(url),
    final_url TEXT NOT NULL, data TEXT NOT NULL, downloaded TEXT NOT NULL,
    PRIMARY KEY (sha, url)
);
CREATE TABLE IF NOT EXISTS leads (
    url TEXT NOT NULL REFERENCES jobs(url), source_url TEXT NOT NULL, titre TEXT,
    PRIMARY KEY (url, source_url)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, date TEXT NOT NULL, url TEXT NOT NULL,
    institution TEXT NOT NULL, state TEXT NOT NULL, final_url TEXT,
    detail TEXT, bytes INTEGER NOT NULL DEFAULT 0
);
"""


def normalize(url):
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username:
        return None
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", parts.query, ""))


def host(url):
    return urlsplit(url).hostname or ""


def base_host(url):
    return host(url).removeprefix("www.")


def url_suffix(url):
    return Path(unquote(urlsplit(url).path)).suffix.lower().lstrip(".")


def enqueue(db, entry, depth=0):
    entry = dict(entry)
    entry["url"] = normalize(entry["url"])
    if not entry["url"]:
        raise ValueError("URL HTTP(S) attendue")
    data = json.dumps(entry, ensure_ascii=False)
    kind = entry["kind"]
    priority = {"document": 0, "html": 0, "listing": 2}[kind]
    db.execute(
        """INSERT INTO jobs(url, kind, priority, depth, data) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(url) DO UPDATE SET kind=excluded.kind, priority=excluded.priority,
        depth=excluded.depth, data=excluded.data,
        state=CASE WHEN jobs.kind!=excluded.kind THEN 'pending' ELSE jobs.state END
        WHERE excluded.priority < jobs.priority
        OR (excluded.priority = jobs.priority AND excluded.depth < jobs.depth)
        OR (excluded.depth=0 AND jobs.depth=0 AND excluded.priority=jobs.priority)
        """,
        (entry["url"], kind, priority, depth, data),
    )
    if entry.get("source_url"):
        db.execute(
            "INSERT OR IGNORE INTO leads VALUES (?, ?, ?)",
            (entry["url"], entry["source_url"], entry.get("titre") or entry.get("titre_source")),
        )


def load_seeds(db, files):
    for file in files:
        entries = json.loads(file.read_text(encoding="utf-8"))
        for entry in entries:
            if entry["domaine"] not in DOMAINS:
                raise ValueError(f"Domaine inconnu dans {file.name}: {entry['domaine']}")
            for key in ("url_include", "html_include"):
                if entry.get(key):
                    re.compile(entry[key])
            url = normalize(entry["url"])
            enqueue(db, entry)
            db.execute(
                "INSERT OR REPLACE INTO seeds VALUES (?, ?, ?)",
                (url, entry["institution"], json.dumps(entry, ensure_ascii=False)),
            )
    db.commit()


class AccessError(Exception):
    def __init__(self, state, detail, url=None, size=0):
        super().__init__(detail)
        self.state = state
        self.url = url
        self.size = size


class Web:
    def __init__(self, allowed, delay, timeout, max_bytes, state_file=STATE_FILE):
        self.allowed = allowed
        self.delay = delay
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.robots = {}
        self.last_request = {}
        self.locks = defaultdict(threading.Lock)
        self.policy_locks = defaultdict(threading.Lock)
        self.local = threading.local()
        namespace = hashlib.sha256(str(state_file.resolve()).encode()).hexdigest()[:12]
        self.partial_dir = ROOT / "logs" / "partiels" / namespace
        self.partial_dir.mkdir(parents=True, exist_ok=True)

    @property
    def session(self):
        if not hasattr(self.local, "session"):
            self.local.session = requests.Session()
            self.local.session.headers.update({
                "User-Agent": AGENT, "Accept-Language": "fr,en;q=0.5", "Connection": "close",
            })
        return self.local.session

    def allowed_url(self, url):
        current = base_host(url)
        return any(current == domain or current.endswith("." + domain) for domain in self.allowed)

    def request(self, url, headers=None, for_robots=False):
        for _ in range(7):
            if not self.allowed_url(url) or (not for_robots and EXCLUDED.search(url)):
                raise AccessError("restriction", "Destination hors des sources publiques autorisées", url)
            key = base_host(url)
            with self.locks[key]:
                minimum = self.delay
                parser = self.robots.get((urlsplit(url).scheme, host(url)))
                if isinstance(parser, RobotFileParser):
                    minimum = max(minimum, parser.crawl_delay(AGENT) or parser.crawl_delay("*") or 0)
                    rate = parser.request_rate(AGENT) or parser.request_rate("*")
                    if rate:
                        minimum = max(minimum, rate.seconds / rate.requests)
                gap = minimum - (time.monotonic() - self.last_request.get(key, 0))
                if gap > 0:
                    time.sleep(gap)
                self.last_request[key] = time.monotonic()
            response = self.session.get(
                url, headers=headers, timeout=(self.timeout, self.timeout),
                stream=True, allow_redirects=False,
            )
            if response.is_redirect:
                target = normalize(urljoin(url, response.headers["Location"]))
                response.close()
                if not target or (for_robots and not urlsplit(target).path.endswith("/robots.txt")):
                    raise AccessError("restriction", "Redirection incompatible avec une requête publique", url)
                url = target
                if not for_robots:
                    self.check_robots(url)
                continue
            return response
        raise AccessError("echec", "Trop de redirections", url)

    def check_robots(self, url):
        parts = urlsplit(url)
        key = (parts.scheme, host(url))
        with self.policy_locks[key]:
            self.load_robots(parts, key)
        rules = self.robots[key]
        if rules is False or (isinstance(rules, RobotFileParser) and not rules.can_fetch(AGENT, url)):
            raise AccessError("restriction", "Accès exclu par robots.txt ou par le serveur", url)

    def load_robots(self, parts, key):
        if key not in self.robots:
            robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
            with self.request(robots_url, for_robots=True) as response:
                if response.status_code in (404, 410):
                    self.robots[key] = True
                elif response.status_code in (401, 403):
                    self.robots[key] = False
                elif response.ok and response.status_code != 304:
                    content = []
                    total = 0
                    for chunk in response.iter_content(32768):
                        total += len(chunk)
                        if total > 512 * 1024:
                            break
                        content.append(chunk)
                    rules = b"".join(content).decode("utf-8-sig", errors="replace")
                    if rules.lstrip().startswith("<") and BLOCKED.search(rules[:2000]):
                        raise AccessError("restriction", "Protection technique sur robots.txt", robots_url)
                    parser = RobotFileParser(robots_url)
                    parser.parse(rules.splitlines())
                    self.robots[key] = parser
                else:
                    raise AccessError("echec", f"robots.txt: HTTP {response.status_code}", robots_url)

    def fetch(self, url, etag=None, modified=None, resume=False):
        self.check_robots(url)
        conditional = {header: value for header, value in (("If-None-Match", etag), ("If-Modified-Since", modified)) if value}
        key = hashlib.sha256(url.encode()).hexdigest()
        partial = self.partial_dir / (key + ".part")
        sidecar = partial.with_suffix(".json")
        offset = 0
        previous = {}
        if resume:
            conditional["Accept-Encoding"] = "identity"
            if partial.exists() and sidecar.exists():
                try:
                    previous = json.loads(sidecar.read_text(encoding="utf-8"))
                    offset = partial.stat().st_size
                except (OSError, ValueError):
                    offset = 0
                else:
                    if offset and previous.get("validator"):
                        conditional = {"Accept-Encoding": "identity", "Range": f"bytes={offset}-",
                                       "If-Range": previous["validator"]}
        with self.request(url, conditional) as response:
            final_url, headers = response.url, response.headers
            status = response.status_code
            if status == 304:
                return final_url, headers, None, 0
            if status >= 400:
                if status == 416 and offset:
                    partial.unlink(missing_ok=True)
                    sidecar.unlink(missing_ok=True)
                state = "restriction" if status in (401, 403, 451) else "echec"
                raise AccessError(state, f"HTTP {status}", final_url)
            append = status == 206 and offset > 0
            content_range = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", headers.get("Content-Range", ""))
            encoding = headers.get("Content-Encoding", "identity").lower()
            if status == 206 and (not append or not content_range or int(content_range[1]) != offset or encoding != "identity"):
                partial.unlink(missing_ok=True)
                sidecar.unlink(missing_ok=True)
                raise AccessError("echec", "Plage HTTP partielle incohérente", final_url)
            length = headers.get("Content-Length", "")
            expected = int(content_range[3]) if append else int(length) if length.isdecimal() and encoding == "identity" else None
            validator = headers.get("ETag")
            if not validator or validator.startswith("W/"):
                validator = headers.get("Last-Modified")
            if append:
                prior = previous["validator"]
                validator = headers.get("ETag" if prior.startswith('"') else "Last-Modified") or prior
            if append and validator != previous["validator"]:
                partial.unlink(missing_ok=True)
                sidecar.unlink(missing_ok=True)
                raise AccessError("echec", "Le document a changé pendant la reprise HTTP", final_url)
            retained = resume and encoding == "identity" and bool(validator) and headers.get("Content-Type", "").split(";", 1)[0] not in {"text/html", "application/xhtml+xml"}
            protect_old = retained and not append and offset > 0 and validator == previous.get("validator")
            if retained and not append and not protect_old:
                partial.unlink(missing_ok=True)
                sidecar.write_text(json.dumps({"validator": validator}), encoding="utf-8")
            temporary = tempfile.NamedTemporaryFile(dir=ROOT / "logs", prefix=".part-", delete=False)
            path = Path(temporary.name)
            persistent_target = retained and not protect_old
            if persistent_target:
                temporary.close()
                path.unlink()
                path = partial
            size = offset if append else 0
            try:
                with (path.open("ab" if append else "wb") if persistent_target else temporary) as out:
                    for chunk in response.iter_content(32 * 1024):
                        size += len(chunk)
                        if size > self.max_bytes:
                            raise AccessError("verification_manuelle", "Taille supérieure à la limite configurée", final_url, size)
                        out.write(chunk)
                if expected is not None and size != expected:
                    raise AccessError("echec", f"Réception incomplète: {size}/{expected} octets", final_url)
            except BaseException as error:
                can_resume = not isinstance(error, AccessError) or error.state == "echec"
                if protect_old:
                    if can_resume and path.stat().st_size > offset:
                        path.replace(partial)
                    else:
                        path.unlink(missing_ok=True)
                elif not retained or size == 0 or not can_resume:
                    path.unlink(missing_ok=True)
                    sidecar.unlink(missing_ok=True)
                raise
            if retained:
                sidecar.unlink(missing_ok=True)
                if protect_old:
                    partial.unlink(missing_ok=True)
            elif partial.exists() and not append:
                partial.unlink(missing_ok=True)
                sidecar.unlink(missing_ok=True)
            return final_url, headers, path, size


def identify(path, headers, url):
    import zipfile

    with path.open("rb") as file:
        signature = file.read(4096)
    if b"%PDF-" in signature[:1024]:
        with path.open("rb") as file:
            file.seek(max(0, path.stat().st_size - 8192))
            if b"%%EOF" not in file.read():
                raise ValueError("PDF sans marque de fin %%EOF")
        return "pdf"
    if signature.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(path) as zipped:
            files = set(zipped.namelist())
            if any(item.flag_bits & 1 for item in zipped.infolist()):
                raise ValueError("Archive chiffrée")
            if sum(item.file_size for item in zipped.infolist()) > 512 * 1024 * 1024:
                raise ValueError("Archive décompressée trop volumineuse")
            damaged = zipped.testzip()
            if damaged:
                raise ValueError(f"Archive endommagée: {damaged}")
            if "word/document.xml" in files:
                return "docx"
            if "xl/workbook.xml" in files:
                return "xlsx"
            if "mimetype" in files:
                return SUPPORTED_MIME.get(zipped.read("mimetype").decode("ascii"))
    if signature.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return url_suffix(url) if url_suffix(url) in ("doc", "xls") else None
    mime = headers.get("Content-Type", "").split(";", 1)[0].lower()
    if re.search(br"(?i)<(?:!doctype\s+html|html\b|head\b|body\b)", signature) or mime in ("text/html", "application/xhtml+xml"):
        return "html"
    if mime == "text/csv" or url_suffix(url) == "csv" and b"\0" not in signature:
        return "csv"
    return None


def legal_context(element):
    title = text_title(element.get("title"))
    label = text_title(element.get_text(" ", strip=True)) or text_title(element.get("aria-label")) or title
    parent = element.find_parent(["tr", "li"])
    surrounding = clean(parent.get_text(" ", strip=True))[:500] if parent else ""
    return label, surrounding


def discover_legiburkina(soup, page, entry):
    if base_host(page) != "legiburkina.gov.bf" or urlsplit(page).path != "/documents-publics":
        return []
    embedded = soup.select_one("[data-page]")
    if not embedded:
        return []
    try:
        pagination = json.loads(embedded["data-page"])["props"]["documents"]
    except (KeyError, ValueError, TypeError):
        return []
    children = []
    for record in pagination.get("data", []):
        title = clean(record.get("description"))
        reference = clean(record.get("reference"))
        if not record.get("fichier") or not domain_matches(title) or not (reference or LEGAL.search(fold(title))):
            continue
        candidate = normalize(urljoin(page, record["fichier"]))
        if not candidate or base_host(candidate) != "legiburkina.gov.bf" or not DOC_URL.search(candidate):
            continue
        primary, secondary = classify(title, entry["domaine"])
        children.append({
            "url": candidate, "kind": "document", "institution": entry["institution"],
            "juridiction": "Burkina Faso", "domaine": primary, "domaines_secondaires": secondary,
            "source_url": page, "titre": title, "reference": reference or None,
            "type_texte": (record.get("type") or {}).get("libelle"),
        })
    following = pagination.get("next_page_url")
    if following:
        candidate = normalize(urljoin(page, following))
        if candidate and base_host(candidate) == "legiburkina.gov.bf" and urlsplit(candidate).path == "/documents-publics":
            children.append({**entry, "url": candidate, "source_url": page})
    return children


def discover_cima(soup, page, entry):
    """Extrait aussi les liens PDF dont le bouton contient uniquement une icône."""
    if base_host(page) != CIMA_HOST:
        return []
    page_path = urlsplit(page).path
    detail = CIMA_DETAIL.fullmatch(page_path)
    heading = soup.find("h1") if detail else None
    issuer = {
        "/decisions-de-la-crca/": "Commission régionale de contrôle des assurances (CIMA)",
        "/decisions-du-cma/": "Conseil des ministres des assurances (CIMA)",
        "/reglements-du-conseil-des-ministres/": "Conseil des ministres des assurances (CIMA)",
    }.get(page_path)
    children = []
    for link in soup.select("a[href]" if detail else "tr a[href]"):
        target = normalize(urljoin(page, link["href"]))
        if not target or base_host(target) != CIMA_HOST or url_suffix(target) not in FORMAT_SUFFIXES:
            continue
        if not urlsplit(target).path.startswith("/wp-content/uploads/"):
            continue
        date_signature = None
        if detail:
            button = fold(link.get_text(" ", strip=True) or link.get("aria-label") or link.get("title") or "")
            if "telecharg" not in button and not link.has_attr("download"):
                continue
            title = clean(heading.get_text(" ", strip=True)) if heading else entry.get("titre_source")
        else:
            cells = link.find_parent("tr").find_all("td", recursive=False)
            if len(cells) < 3 or link.find_parent("td") is not cells[-1]:
                continue
            date_signature, title = (clean(cell.get_text(" ", strip=True)) for cell in cells[:2])
        doc = {"url": requests.utils.requote_uri(target), "source_url": page, "kind": "document", "institution": "CIMA",
               "domaine": "07", "juridiction": "CIMA"}
        if title:
            doc["titre"] = title
            kind = CIMA_TEXT_TYPE.match(title)
            if kind:
                doc["type_texte"] = kind[1]
        if date_signature and re.match(r"^\d{1,2}(?:er)?\s+\w+\s+\d{4}$", date_signature):
            doc["date_signature_source"] = date_signature
        if issuer:
            doc["institution_emettrice"] = issuer
        if issuer and page_path == "/decisions-de-la-crca/":
            doc["applicabilite_burkina_faso"] = "portee_individuelle_a_verifier"
            doc["pays_concernes"] = []
        children.append(doc)
    return children


def discover(soup, page, entry, web):
    selector = entry.get("link_selector")
    if selector:
        elements = soup.select(selector)
    else:
        content = soup.select_one(CONTENT_SELECTOR) or soup
        elements = content.select(LINK_SELECTOR)
        elements.extend(soup.select('a[rel~="next"], a[rel~="prev"], a[href*="page="], a[href*="/page/"]'))
    results = {child["url"]: child for child in discover_legiburkina(soup, page, entry)}
    cima_files = [child for child in discover_cima(soup, page, entry) if web.allowed_url(child["url"])]
    if cima_files and CIMA_DETAIL.fullmatch(urlsplit(page).path):
        return cima_files
    results.update((child["url"], child) for child in cima_files)
    for element in elements:
        link = element.get("href") or element.get("src") or element.get("data") or element.get("data-href")
        if not link:
            continue
        target = normalize(urljoin(page, link))
        if not target or target == page or EXCLUDED.search(target):
            continue
        if base_host(target) == CIMA_HOST and urlsplit(target).path.startswith("/wp-content/uploads/"):
            target = requests.utils.requote_uri(target)
        if not web.allowed_url(target):
            continue
        label, surrounding = legal_context(element)
        if base_host(target) != base_host(page) and not entry.get("external_documents"):
            continue
        source_text = " ".join((label, surrounding, source_title(target)))
        is_direct = url_suffix(target) in FORMAT_SUFFIXES or DOC_URL.search(target)
        include = entry.get("url_include")
        in_nav = include and re.search(include, target)
        page_nav = NAV.search(target) and urlsplit(target).path.rstrip("/") == urlsplit(page).path.rstrip("/")
        is_detail = entry.get("html_include") and re.search(entry["html_include"], target)
        if not is_direct and not is_detail and not in_nav and not page_nav:
            if include or not (LEGAL.search(fold(source_text)) and domain_matches(source_text)):
                continue
        if (is_direct or is_detail) and entry.get("thematic") and not domain_matches(source_text):
            continue
        kind = "document" if is_direct else "html" if is_detail else "listing"
        keep = ("institution", "domaine", "juridiction", "external_documents", "url_include", "html_selector",
                "html_include", "link_selector", "thematic", "depth", "navigation_only", "source_controller")
        child = {key: entry[key] for key in keep if key in entry and (kind == "listing" or key != "link_selector")}
        child.update(url=target, kind=kind, source_url=page)
        if label:
            child["titre_source"] = label
        elif surrounding:
            child["titre_source"] = surrounding
        if kind != "listing":
            child["domaine"], child["domaines_secondaires"] = classify(source_text, entry["domaine"])
        if entry.get("navigation_only") and kind == "listing" and not (page_nav or in_nav):
            continue
        previous = results.get(target)
        if not previous or not previous.get("titre") and len(child.get("titre_source", "")) > len(previous.get("titre_source", "")):
            results[target] = child
    return list(results.values())


def process(web, row, args):
    entry = json.loads(row["data"])
    url = row["url"]
    last = None
    for attempt in range(args.essais):
        temp = None
        try:
            final, headers, temp, size = web.fetch(url, row["etag"], row["modified"], resume=entry["kind"] == "document")
            if temp is None:
                return "inchange", final, None, 0, headers, None, None, []
            fmt = identify(temp, headers, final)
            if fmt == "html":
                content = temp.read_bytes()
                soup = BeautifulSoup(content, "html.parser")
                title = clean(soup.title.get_text(" ", strip=True)) if soup.title else ""
                body = soup.get_text(" ", strip=True)
                if BLOCKED.search(title) or BLOCKED.search(body[:400]) and len(body) < 4500:
                    raise AccessError("restriction", title or "Page d’accès ou de maintenance", final, size)
                children = discover(soup, final, entry, web)
                if entry["kind"] == "listing":
                    temp.unlink()
                    note = None if children else "Aucun lien retenu; vérifier le périmètre, le rendu ou les téléchargements"
                    return "explore", final, note, size, headers, None, None, children
                if entry["kind"] == "document":
                    temp.unlink()
                    state = "explore" if any(item["kind"] == "document" for item in children) else "verification_manuelle"
                    return state, final, "HTML intermédiaire reçu à la place d’un fichier", size, headers, None, None, children
                selector = entry.get("html_selector")
                if selector and not soup.select_one(selector):
                    raise AccessError("verification_manuelle", "Section de texte intégral introuvable", final, size)
                if len(body) < 250 or not soup.body:
                    raise AccessError("verification_manuelle", "Page HTML sans corps juridique exploitable", final, size)
                return "telecharge", final, None, size, headers, temp, fmt, [item for item in children if item["kind"] == "document"]
            if not fmt:
                raise AccessError("verification_manuelle", f"Format non reconnu: {headers.get('Content-Type', '?')}", final, size)
            return "telecharge", final, None, size, headers, temp, fmt, []
        except AccessError as error:
            last = error
        except (requests.RequestException, OSError, ValueError) as error:
            last = AccessError("echec", str(error), url)
        except Exception as error:
            logging.exception("Exception imprévue sur %s", url)
            last = AccessError("verification_manuelle", f"{type(error).__name__}: {error}", url)
        if temp:
            temp.unlink(missing_ok=True)
        if last.state != "echec" or re.search(r"HTTP (400|404|410)\b", str(last)):
            break
        if attempt + 1 < args.essais:
            time.sleep(2 ** (attempt + 1))
    return last.state, last.url or url, str(last), last.size, {}, None, None, []


def save_file(db, entry, temp, fmt, final, size, stamp):
    with temp.open("rb") as source:
        sha = hashlib.file_digest(source, "sha256").hexdigest()
    existing = db.execute("SELECT path FROM paths WHERE sha=?", (sha,)).fetchone()
    if existing:
        path = ROOT / existing["path"]
        if path.exists():
            temp.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp.replace(path)
    else:
        issuer = entry.get("institution_emettrice") or entry["institution"]
        date = entry.get("date_adoption") or entry.get("date_publication") or ""
        year = date[:4] if re.match(r"^\d{4}", date) else ""
        title = entry.get("titre") or entry.get("titre_source") or source_title(final)
        components = (
            slug(issuer, 35).upper(), year, slug(entry.get("type_texte", ""), 22).upper(),
            slug(entry.get("reference", ""), 35).upper(), slug(title, 105).upper(),
        )
        name = "_".join(part for part in components if part)[:200]
        directory = ROOT / DOMAINS[entry["domaine"]] / slug(issuer, 70).upper()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{name}.{fmt}"
        if len(components[4]) < 5 or path.exists() and not has_hash(path, sha):
            path = directory / f"{name}_{sha[:12]}.{fmt}"
        if path.exists():
            if not has_hash(path, sha):
                raise RuntimeError(f"Collision de chemin pour des originaux distincts: {path}")
            temp.unlink()
        else:
            temp.replace(path)
        db.execute("INSERT INTO paths VALUES (?, ?, ?, ?, ?)", (sha, str(path.relative_to(ROOT)), fmt, size, stamp))
    db.execute(
        """INSERT INTO observations VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(sha,url) DO UPDATE SET final_url=excluded.final_url,data=excluded.data""",
        (sha, entry["url"], final, json.dumps(entry, ensure_ascii=False), stamp),
    )
    return sha


def has_hash(path, sha):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == sha


def finish(db, row, result, args):
    state, final, detail, size, headers, temp, fmt, children = result
    entry = json.loads(row["data"])
    stamp = now()
    db.execute("BEGIN IMMEDIATE")
    if temp:
        try:
            save_file(db, entry, temp, fmt, final, size, stamp)
        finally:
            temp.unlink(missing_ok=True)
    for child in children:
        child_depth = row["depth"] + 1
        if child["kind"] != "listing" or child_depth <= entry.get("depth", args.profondeur):
            enqueue(db, child, child_depth)
    db.execute(
        """UPDATE jobs SET state=?, visited=?, last_url=?, detail=?,
           etag=coalesce(?, etag), modified=coalesce(?,modified) WHERE url=?""",
        (state, stamp, final, detail, headers.get("ETag"), headers.get("Last-Modified"), row["url"]),
    )
    db.execute(
        "INSERT INTO events(date,url,institution,state,final_url,detail,bytes) VALUES(?,?,?,?,?,?,?)",
        (stamp, row["url"], entry["institution"], state, final, detail, size),
    )
    db.commit()
    logging.info("%s %s %s %s", state, size, row["url"], detail or "")


def reconciler_fiches_cima(db):
    # Une fiche peut rester indisponible alors que son fichier officiel est archivé.
    db.execute("""UPDATE jobs AS fiche SET state='resolu_fichier',
       detail='Fichier officiel archivé via le lien direct; voir l’historique des tentatives sur la fiche.'
       WHERE fiche.kind='listing' AND fiche.state IN ('echec','verification_manuelle')
       AND fiche.url LIKE 'https://cima-afrique.org/document/%'
       AND EXISTS (SELECT 1 FROM leads JOIN observations AS o ON o.url=leads.url
                   WHERE leads.source_url=fiche.url AND (
                     o.final_url LIKE 'https://cima-afrique.org/wp-content/uploads/%' OR
                     o.final_url LIKE 'https://cima-afrique.org/wp-content/code-cima/fr/%'))""")
    db.commit()


def run(args):
    ROOT.joinpath("logs").mkdir(exist_ok=True)
    logging.basicConfig(filename=ROOT / "logs" / "collecte.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    db = sqlite3.connect(args.etat or STATE_FILE, timeout=45)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    files = [Path(file) for file in args.sources or []] or sorted(Path(__file__).parent.glob("sources_*.json"))
    if not files:
        raise SystemExit("Aucune configuration sources_*.json.")
    load_seeds(db, files)
    if args.charger_sources:
        print(db.execute("SELECT count(*) FROM seeds").fetchone()[0], "points d’entrée enregistrés.")
        return
    url_filters = [re.compile(pattern) for pattern in args.filtre_url]
    db.create_function("correspond_url", 1, lambda url: not url_filters or any(pattern.search(url) for pattern in url_filters))
    if args.reessayer:
        db.execute("UPDATE jobs SET state='pending' WHERE state IN ('echec','verification_manuelle','restriction') AND correspond_url(url)")
    if args.reessayer_echoues:
        db.execute("UPDATE jobs SET state='pending' WHERE state='echec' AND correspond_url(url)")
    if args.reessayer_reseau:
        db.execute("""UPDATE jobs SET state='pending' WHERE state='echec' AND correspond_url(url) AND
            (detail LIKE '%timed out%' OR detail LIKE '%Failed to resolve%' OR detail LIKE '%Connection aborted%'
             OR detail LIKE '%Réception incomplète%' OR detail LIKE '%IncompleteRead%'
             OR detail LIKE '%Connection reset by peer%' OR detail LIKE '%UNEXPECTED_EOF_WHILE_READING%'
             OR detail LIKE '%Network is unreachable%'
             OR detail LIKE '%HTTP 429%' OR detail LIKE '%HTTP 502%' OR detail LIKE '%HTTP 503%' OR detail LIKE '%HTTP 504%')""")
    if args.actualiser:
        db.execute("UPDATE jobs SET state='pending' WHERE state IN ('explore','telecharge','inchange','resolu_fichier') AND correspond_url(url)")
    db.commit()
    seeds = [json.loads(row[0]) for row in db.execute("SELECT data FROM seeds")]
    allowed = {base_host(seed["url"]) for seed in seeds}
    allowed.update(hostname for seed in seeds for hostname in seed.get("allowed_hosts", []))
    web = Web(allowed, args.delai, args.timeout, args.taille * 1024 * 1024, args.etat or STATE_FILE)
    partials = {path.stem for path in web.partial_dir.glob("*.part") if path.with_suffix(".json").exists()}
    db.create_function("partiel_present", 1, lambda url: bool(partials) and hashlib.sha256(url.encode()).hexdigest() in partials)
    active = {}
    finished = 0
    exhausted = set()
    visited_by_host = defaultdict(int)
    with ThreadPoolExecutor(max_workers=args.parallelisme) as pool:
        while True:
            if len(active) < args.parallelisme and (not args.limite or finished + len(active) < args.limite):
                busy = defaultdict(int)
                active_urls = {row["url"] for row in active.values()}
                for row in active.values():
                    busy[base_host(row["url"])] += 1
                pending = db.execute("""SELECT * FROM jobs WHERE state='pending' AND correspond_url(url)
                    ORDER BY partiel_present(url) DESC, CASE WHEN visited IS NULL THEN 1 ELSE 0 END, priority, depth, rowid""")
                for row in pending:
                    domain = base_host(row["url"])
                    if row["url"] in active_urls or domain in exhausted or busy[domain] >= args.au_plus_par_hote:
                        continue
                    if args.pages_par_site and row["kind"] == "listing":
                        if visited_by_host[domain] >= args.pages_par_site:
                            continue
                        visited_by_host[domain] += 1
                    active[pool.submit(process, web, row, args)] = row
                    busy[domain] += 1
                    if len(active) >= args.parallelisme or args.limite and finished + len(active) >= args.limite:
                        break
                pending.close()
            if not active:
                break
            ready, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in ready:
                row = active.pop(future)
                result = future.result()
                finish(db, row, result, args)
                if result[0] == "echec" and re.search(r"Failed to resolve|Temporary failure in name resolution", result[2] or "", re.I):
                    exhausted.add(base_host(row["url"]))
                if result[0] == "echec" and "HTTP 429" in (result[2] or ""):
                    exhausted.add(base_host(row["url"]))
                finished += 1
                if finished % 50 == 0:
                    unique = db.execute("SELECT count(*) FROM paths").fetchone()[0]
                    print(f"{finished} URL traitées, {unique} originaux uniques cumulés", flush=True)
    reconciler_fiches_cima(db)
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    print(json.dumps(dict(db.execute("SELECT state, count(*) FROM jobs GROUP BY state")), ensure_ascii=False))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--etat', type=Path, help='Fichier SQLite de la file de reprise')
    parser.add_argument("--sources", action="append", help="Fichier JSON de sources, répétable")
    parser.add_argument("--reessayer", action="store_true")
    parser.add_argument("--reessayer-echoues", action="store_true", help="Relance les échecs de récupération et conserve les restrictions")
    parser.add_argument("--charger-sources", action="store_true", help="Enregistre les configurations sans requête réseau")
    parser.add_argument("--reessayer-reseau", action="store_true", help="Ne relance que les échecs réseau temporaires")
    parser.add_argument("--actualiser", action="store_true")
    parser.add_argument("--profondeur", type=int, default=12)
    parser.add_argument("--pages-par-site", type=int, default=0, help="Plafond optionnel des pages de navigation par site")
    parser.add_argument("--limite", type=int, default=0, help="Plafond optionnel d’URL pour cette exécution")
    parser.add_argument("--filtre-url", action="append", default=[], help="Ne traite que les URL correspondant à un des motifs donnés")
    parser.add_argument("--parallelisme", type=int, default=15)
    parser.add_argument("--au-plus-par-hote", type=int, default=1, help="Nombre maximal de transferts simultanés par hôte")
    parser.add_argument("--delai", type=float, default=0.65, help="Délai minimal entre requêtes par site, en secondes")
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--taille", type=int, default=150, help="Taille maximale d’un fichier, en Mio")
    parser.add_argument("--essais", type=int, default=2)
    args = parser.parse_args()
    if min(args.parallelisme, args.au_plus_par_hote, args.timeout, args.taille, args.essais) <= 0 or args.delai < 0.25:
        parser.error("Valeurs de collecte invalides")
    return args


if __name__ == "__main__":
    run(arguments())
