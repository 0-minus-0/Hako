"""Hako backend: icons."""

import hashlib
import html
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from . import config
from .config import SandboxError
from .common import *  # noqa: F401,F403


def _valid_icon_payload(ext, data):
    """Check that raw bytes look like a safe image of the given extension."""
    if not isinstance(data, (bytes, bytearray)):
        return False
    raw = bytes(data)
    if not raw or len(raw) > config.MAX_ICON_SOURCE_BYTES:
        return False
    ext = str(ext or "").lower()
    if ext == "png":
        return raw.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return raw.startswith(b"\xff\xd8")
    if ext == "webp":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    if ext == "svg":
        low = raw.lower()
        if b"<svg" not in low[:4096]:
            return False
        if any(tok in low for tok in (b"<!doctype", b"<!entity", b"<script", b"<foreignobject")):
            return False
        for match in re.finditer(rb'(?:xlink:)?href\s*=\s*["\']([^"\']+)["\']', low):
            target = match.group(1).strip()
            if not (target.startswith(b"#") or target.startswith(b"data:image/")):
                return False
        return True
    return False


def _load_icon_source(path):
    raw_path = str(path or "").strip()
    if not raw_path or "\x00" in raw_path:
        raise SandboxError("invalid icon file")
    path_abs = os.path.abspath(os.path.expanduser(raw_path))
    if os.path.islink(path_abs) or not os.path.isfile(path_abs):
        raise SandboxError("icon must be a regular image file")
    ext = os.path.splitext(path_abs)[1].lower().lstrip(".")
    if ext not in config.ICON_SOURCE_EXTS:
        raise SandboxError("icon must be a PNG, SVG, JPG or WebP image")
    try:
        if os.path.getsize(path_abs) > config.MAX_ICON_SOURCE_BYTES:
            raise SandboxError("icon file is too large (max 4 MB)")
        with open(path_abs, "rb") as fh:
            data = fh.read(config.MAX_ICON_SOURCE_BYTES + 1)
    except OSError as exc:
        raise SandboxError("could not read icon file: %s" % exc) from exc
    if len(data) > config.MAX_ICON_SOURCE_BYTES or not _valid_icon_payload(ext, data):
        raise SandboxError("file is not a valid %s image" % ext.upper())
    return ext, data


def _validate_icon_url(value):
    raw = str(value or "").strip()
    if not raw or len(raw) > 2048:
        raise SandboxError("enter a valid http(s) URL")
    if any(ch.isspace() or ord(ch) < 32 for ch in raw) or "\\" in raw:
        raise SandboxError("URL must not contain spaces or backslashes")
    if raw.startswith("//"):
        raw = "https:" + raw
    elif re.match(r"^https?://", raw, re.I):
        pass
    elif re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw) and not re.match(r"^[A-Za-z0-9.-]+:\d+(?:/|$)", raw):
        raise SandboxError("URL must be an http:// or https:// address")
    else:
        raw = "https://" + raw
    try:
        parts = urllib.parse.urlsplit(raw)
    except ValueError as exc:
        raise SandboxError("invalid URL") from exc
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise SandboxError("URL must be an http:// or https:// address")
    if parts.username or parts.password:
        raise SandboxError("URL must not contain credentials")
    return raw


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe = _validate_icon_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, safe)


_RETRY_HTTP_CODES = frozenset((403, 429, 500, 502, 503, 504))


def _http_get(url, max_bytes=config.MAX_ICON_SOURCE_BYTES, timeout=10):
    safe = _validate_icon_url(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler)
    for attempt in range(2):
        req = urllib.request.Request(safe, headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Hako/1.2",
            "Accept": "*/*",
        })
        try:
            with opener.open(req, timeout=timeout) as resp:
                final_url = _validate_icon_url(resp.geturl())
                ctype = (resp.headers.get_content_type() or "").lower()
                data = resp.read(max_bytes + 1)
            break
        except SandboxError:
            raise
        except urllib.error.HTTPError as exc:
            if attempt == 0 and exc.code in _RETRY_HTTP_CODES:
                time.sleep(0.75)
                continue
            detail = getattr(exc, "reason", "") or str(exc) or exc.__class__.__name__
            raise SandboxError("could not download %s (%s)" % (url, str(detail)[:120])) from exc
        except Exception as exc:  # noqa: BLE001 — network/HTTP errors become a clean message
            detail = getattr(exc, "reason", "") or str(exc) or exc.__class__.__name__
            raise SandboxError("could not download %s (%s)" % (url, str(detail)[:120])) from exc
    if len(data) > max_bytes:
        raise SandboxError("downloaded icon is too large (max 4 MB)")
    return bytes(data), ctype, final_url


def _detect_image_ext(data):
    raw = bytes(data or b"")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8"):
        return "jpg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    head = raw[:1024].lstrip().lower()
    if b"<svg" in head and b"<html" not in head and not head.startswith(b"<!doctype html"):
        if head.startswith((b"<svg", b"<?xml", b"<!--", b"<!doctype svg")):
            return "svg"
    return ""


def _looks_like_html(data, ctype=""):
    ct = str(ctype or "").lower()
    if ct.startswith("text/html") or ct in ("application/xhtml+xml",):
        return True
    head = bytes(data or b"")[:4096].lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html")) or b"<html" in head[:512]


def _html_attr(tag, name):
    match = re.search(
        r"\b%s\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))" % re.escape(name),
        tag, re.I,
    )
    if not match:
        return ""
    value = next((g for g in match.groups() if g is not None), "")
    return html.unescape(value).strip()


def _discover_site_icons(page, base_url):
    text = bytes(page or b"")[:200000].decode("utf-8", "replace")
    base = _validate_icon_url(base_url)
    apples = []
    icons = []
    for tag in re.findall(r"<link\b[^>]*>", text, re.I | re.S):
        rel = _html_attr(tag, "rel").lower()
        href = _html_attr(tag, "href")
        if not href:
            continue
        resolved = urllib.parse.urljoin(base, href)
        try:
            if urllib.parse.urlsplit(resolved).scheme.lower() not in ("http", "https"):
                continue
        except ValueError:
            continue
        if "apple-touch-icon" in rel:
            apples.append(resolved)
        elif "icon" in rel.split():
            icons.append(resolved)
    out = []
    def add(url):
        if url and url not in out:
            out.append(url)
    for url in apples:
        add(url)
    add(urllib.parse.urljoin(base, "/apple-touch-icon.png"))
    for url in icons:
        add(url)
    host = urllib.parse.urlsplit(base).hostname or ""
    if host:
        add("https://www.google.com/s2/favicons?domain=%s&sz=256" % urllib.parse.quote(host))
    return out


def _download_icon_candidate(url):
    try:
        data, _, _ = _http_get(url, config.MAX_ICON_SOURCE_BYTES, timeout=10)
    except SandboxError:
        return None
    ext = _detect_image_ext(data)
    if not ext or not _valid_icon_payload(ext, data):
        return None
    return ext, data


def _resolve_icon_from_url(value):
    url = _validate_icon_url(value)
    data, ctype, final_url = _http_get(url, config.MAX_ICON_SOURCE_BYTES, timeout=10)
    ext = _detect_image_ext(data)
    if ext and _valid_icon_payload(ext, data):
        return ext, data, url
    if str(ctype or "").startswith("image/"):
        raise SandboxError("image must be PNG, SVG, JPG or WebP")
    if not _looks_like_html(data, ctype):
        raise SandboxError("URL did not return an image or web page")
    for candidate in _discover_site_icons(data, final_url):
        got = _download_icon_candidate(candidate)
        if got:
            return got[0], got[1], candidate
    raise SandboxError(
        "could not find a site icon — paste a direct PNG/SVG/JPG/WebP URL "
        "(for example from homarr-labs/dashboard-icons)"
    )


def _override_icon_files(agent_id):
    if not _valid_id(agent_id) or not os.path.isdir(config.ICON_OVERRIDE_DIR):
        return []
    prefix = agent_id + "-"
    out = []
    try:
        names = sorted(os.listdir(config.ICON_OVERRIDE_DIR))
    except OSError:
        return []
    for name in names:
        if not name.startswith(prefix) or not name.endswith(".png"):
            continue
        path = os.path.join(config.ICON_OVERRIDE_DIR, name)
        if os.path.isfile(path) and not os.path.islink(path):
            out.append(path)
    return out


def _remove_override_icons(agent_id, keep=None):
    keep_abs = os.path.abspath(keep) if keep else ""
    for old in _override_icon_files(agent_id):
        if keep_abs and os.path.abspath(old) == keep_abs:
            continue
        try:
            os.remove(old)
        except OSError:
            pass


def _box_icon_override(agent_id):
    files = _override_icon_files(agent_id)
    if not files:
        return ""
    try:
        return max(files, key=lambda p: (os.path.getmtime(p), p))
    except OSError:
        return files[-1]


def _box_icon_effective(defn, agent_id=None):
    aid = agent_id or defn.get("id", "")
    override = _box_icon_override(aid)
    if override:
        return override
    return defn.get("icon") or os.path.join(config.ASSETS_DIR, "badge.png")


def _convert_icon_bytes_to_png(ext, raw, size=512, allow_magick_svg=False):
    ext = str(ext or "").lower()
    if ext not in config.ICON_SOURCE_EXTS or not _valid_icon_payload(ext, raw):
        raise SandboxError("file is not a valid %s image" % ext.upper())
    raw = bytes(raw)
    os.makedirs(config.STATE_DIR, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix=".icon-conv-", dir=config.STATE_DIR)
    try:
        src = os.path.join(tmpdir, "source.%s" % ext)
        with open(src, "wb") as fh:
            fh.write(raw)
        try:
            os.chmod(src, 0o600)
        except OSError:
            pass
        out = os.path.join(tmpdir, "icon.png")
        ok = False
        if ext == "svg" and os.path.exists(config.RSVG):
            rc, _, _ = _run([config.RSVG, "-w", str(size), "-h", str(size), src, "-o", out], timeout=60)
            ok = rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0
        elif ext != "svg" and os.path.exists(config.MAGICK):
            rc, _, _ = _run([
                config.MAGICK, src, "-background", "none", "-resize", "%dx%d" % (size, size),
                "-gravity", "center", "-extent", "%dx%d" % (size, size), "-strip", out,
            ], timeout=60)
            ok = rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0
        if not ok and ext == "svg" and allow_magick_svg and os.path.exists(config.MAGICK):
            rc, _, _ = _run([
                config.MAGICK, src, "-background", "none", "-resize", "%dx%d" % (size, size),
                "-gravity", "center", "-extent", "%dx%d" % (size, size), out,
            ], timeout=60)
            ok = rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0
        if not ok and ext == "png" and allow_magick_svg and not os.path.exists(config.MAGICK):
            shutil.copyfile(src, out)
            ok = os.path.exists(out) and os.path.getsize(out) > 0
        if not ok:
            if ext == "svg" and not os.path.exists(config.RSVG) and not allow_magick_svg:
                raise SandboxError("SVG icon conversion requires rsvg-convert")
            if ext != "svg" and not os.path.exists(config.MAGICK):
                raise SandboxError("ImageMagick is required to convert icons")
            raise SandboxError("could not convert icon image")
        try:
            if os.path.getsize(out) > config.MAX_ICON_OUTPUT_BYTES:
                raise SandboxError("converted icon is too large")
            with open(out, "rb") as fh:
                png = fh.read()
        except OSError as exc:
            raise SandboxError("could not read converted icon") from exc
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise SandboxError("converted icon is not a PNG image")
        return png
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _apply_custom_icon_bytes(agent_id, defn, ext, raw):
    png = _convert_icon_bytes_to_png(ext, raw, 512)
    _ensure_state_dirs()
    os.makedirs(config.ICON_OVERRIDE_DIR, exist_ok=True)
    digest = hashlib.sha256(png).hexdigest()[:16]
    dest = os.path.join(config.ICON_OVERRIDE_DIR, "%s-%s.png" % (agent_id, digest))
    _remove_override_icons(agent_id, keep=dest)
    tmpdest = dest + ".tmp.%d" % os.getpid()
    with open(tmpdest, "wb") as fh:
        fh.write(png)
    try:
        os.chmod(tmpdest, 0o600)
    except OSError:
        pass
    os.replace(tmpdest, dest)
    return dest


def _apply_custom_icon(agent_id, defn, src_path):
    ext, raw = _load_icon_source(src_path)
    return _apply_custom_icon_bytes(agent_id, defn, ext, raw)


def _pick_image_file(title):
    tool = config.OMARCHY_FILE_SELECT if os.path.exists(config.OMARCHY_FILE_SELECT) else shutil.which("omarchy-file-select")
    if not tool:
        raise SandboxError("file chooser is not available (omarchy-file-select missing)")
    rc, out, err = _run([
        tool, "--title", _clean_meta(title, 80),
        "--extensions", " ".join(config.ICON_SOURCE_EXTS),
    ], timeout=600)
    if rc == 1:
        return ""
    if rc != 0:
        lines = (err or out or "").strip().splitlines()
        raise SandboxError("could not open file chooser: %s" % (lines[0] if lines else "unknown error"))
    for line in (out or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def _badge_icon(src, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if not os.path.exists(src):
        src = os.path.join(config.ASSETS_DIR, "badge.png")
    if shutil.which("magick") and os.path.exists(config.BADGE):
        try:
            rc, _, _ = _run([
                config.MAGICK, src, "-resize", "512x512", "-background", "none",
                "-gravity", "center", "-extent", "512x512",
                "(", config.BADGE, "-resize", "160x160", ")",
                "-gravity", "SouthEast", "-geometry", "+8+8", "-composite", dest,
            ], timeout=60)
            if rc == 0 and os.path.exists(dest):
                return dest
        except SandboxError:
            pass
    try:
        shutil.copyfile(src, dest)
        return dest
    except OSError:
        return src


def _find_icon_in_container(container, names):
    """Find the first readable icon file for any candidate name inside a box."""
    cleaned = []
    for raw in names:
        name = str(raw or "").strip()
        if not name:
            continue
        if name.startswith("/"):
            if ".." not in name and re.match(r"^/[A-Za-z0-9_@+./-]{1,160}$", name):
                cleaned.append(name)
        elif _ICON_NAME_RE.match(name):
            cleaned.append(name)
    if not cleaned:
        return ""
    dirs = (
        "/usr/share/icons/hicolor/256x256/apps",
        "/usr/share/icons/hicolor/128x128/apps",
        "/usr/share/icons/hicolor/scalable/apps",
        "/usr/share/icons/hicolor/64x64/apps",
        "/usr/share/icons/hicolor/48x48/apps",
        "/usr/share/icons/Adwaita/256x256/apps",
        "/usr/share/icons/Adwaita/128x128/apps",
        "/usr/share/icons/Adwaita/scalable/apps",
        "/usr/share/icons/Adwaita/64x64/apps",
        "/usr/share/icons/Adwaita/48x48/apps",
        "/usr/share/pixmaps",
    )
    # Iterate candidate names and stop at the first readable icon file.
    script = "for name in %s; do\n" % " ".join(shlex.quote(n) for n in cleaned)
    script += '  case "$name" in\n'
    script += '    /*) [ -r "$name" ] && { printf "%s\\n" "$name"; exit 0; } ;;\n'
    script += '    *) for d in ' + " ".join(dirs) + '; do for e in png svg; do [ -r "$d/$name.$e" ] && { printf "%s\\n" "$d/$name.$e"; exit 0; }; done; done ;;\n'
    script += "  esac\n"
    script += "done\n"
    rc, out, _ = _incus(["exec", container, "--", "bash", "-lc", script], timeout=30)
    if rc != 0:
        return ""
    for line in (out or "").splitlines():
        path = line.strip()
        if path.startswith("/") and ".." not in path and re.match(r"^/[A-Za-z0-9_@+./-]{1,200}$", path):
            return path
    return ""


def _monogram_icon(agent_id, label):
    """Fallback card icon: a simple Hako tile with the package initial."""
    letter = "H"
    for ch in str(label or ""):
        if ch.isalnum():
            letter = ch.upper()
            break
    tile = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">'
        '<rect x="8" y="8" width="240" height="240" rx="54" fill="#12252B"/>'
        '<rect x="12" y="12" width="232" height="232" rx="50" fill="none" stroke="#3FB8AF" stroke-width="8"/>'
        '<text x="128" y="172" text-anchor="middle" font-family="DejaVu Sans, sans-serif" '
        'font-size="132" font-weight="700" fill="#7FE3D8">%s</text></svg>'
    ) % letter
    dest = os.path.join(config.ICONS_DIR, "%s.png" % agent_id)
    tmpdir = tempfile.mkdtemp(prefix=".mono-", dir=config.STATE_DIR)
    try:
        src = os.path.join(tmpdir, "mono.svg")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(tile)
        if os.path.exists(config.RSVG):
            rc, _, _ = _run([config.RSVG, "-w", "256", "-h", "256", src, "-o", dest], timeout=30)
            if rc == 0 and os.path.exists(dest) and os.path.getsize(dest) > 0:
                try:
                    os.chmod(dest, 0o600)
                except OSError:
                    pass
                return dest
    except (OSError, SandboxError):
        pass
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return ""


def _store_state_icon(agent_id, ext, raw, size=256, allow_magick_svg=False):
    png = _convert_icon_bytes_to_png(ext, raw, size, allow_magick_svg=allow_magick_svg)
    _ensure_state_dirs()
    os.makedirs(config.ICONS_DIR, exist_ok=True)
    dest = os.path.join(config.ICONS_DIR, "%s.png" % agent_id)
    tmpdest = dest + ".tmp.%d" % os.getpid()
    with open(tmpdest, "wb") as fh:
        fh.write(png)
    try:
        os.chmod(tmpdest, 0o600)
    except OSError:
        pass
    os.replace(tmpdest, dest)
    return dest


def _extract_package_icon(container, package, meta, agent_id):
    """Copy an installed package's icon out of its box into Hako state."""
    if not _valid_id(agent_id) or not _valid_pkg(package):
        return ""
    names = []
    icon_field = str((meta or {}).get("Icon") or "").strip()
    if icon_field:
        if not icon_field.startswith("/") and icon_field.lower().endswith((".png", ".svg")):
            names.append(os.path.splitext(icon_field)[0])
        names.append(icon_field)
    stem = str((meta or {}).get("_desktop_stem") or "").strip()
    if stem:
        names.append(stem)
    names.append(package)
    for suffix in ("-bin", "-git", "-nightly", "-app", "-desktop"):
        if package.endswith(suffix) and len(package) > len(suffix):
            names.append(package[:-len(suffix)])
    icon_path = _find_icon_in_container(container, names)
    if not icon_path:
        return ""
    ext = os.path.splitext(icon_path)[1].lower().lstrip(".")
    if ext not in config.ICON_SOURCE_EXTS:
        return ""
    try:
        rc, data, _ = _incus(["exec", container, "--", "bash", "-lc",
                              "cat %s" % shlex.quote(icon_path)], timeout=30, binary=True)
    except SandboxError:
        return ""
    if rc != 0 or not isinstance(data, (bytes, bytearray)) or not (32 <= len(data) <= 400000):
        return ""
    raw = bytes(data)
    if not _valid_icon_payload(ext, raw):
        return ""
    try:
        return _store_state_icon(agent_id, ext, raw, size=256, allow_magick_svg=True)
    except (OSError, SandboxError):
        return ""


def _package_homepage_url(container, package, meta):
    url = str((meta or {}).get("URL") or "").strip()
    if re.match(r"^https?://", url, re.I):
        return url
    try:
        rc, out, _ = _incus([
            "exec", container, "--", "bash", "-lc",
            "LC_ALL=C pacman -Si %s 2>/dev/null | awk -F': ' '/^URL[[:space:]]*:/{print $2; exit}'"
            % shlex.quote(package),
        ], timeout=30)
        if rc == 0:
            for line in (out or "").splitlines():
                candidate = line.strip()
                if re.match(r"^https?://", candidate, re.I):
                    return candidate
    except SandboxError:
        pass
    return ""


def _fetch_package_site_icon(container, package, meta, agent_id):
    if not _valid_id(agent_id) or not _valid_pkg(package):
        return ""
    homepage = _package_homepage_url(container, package, meta)
    if not homepage:
        return ""
    try:
        ext, raw, _ = _resolve_icon_from_url(homepage)
        return _store_state_icon(agent_id, ext, raw, size=256)
    except (OSError, SandboxError):
        return ""


def _resolve_package_card_icon(container, package, meta, agent_id):
    icon = _extract_package_icon(container, package, meta, agent_id)
    if icon:
        return icon
    fetched = _fetch_package_site_icon(container, package, meta, agent_id)
    if fetched:
        return fetched
    return _monogram_icon(agent_id, package)


__all__ = ['_valid_icon_payload', '_load_icon_source', '_validate_icon_url', '_SafeRedirectHandler', '_RETRY_HTTP_CODES', '_http_get', '_detect_image_ext', '_looks_like_html', '_html_attr', '_discover_site_icons', '_download_icon_candidate', '_resolve_icon_from_url', '_override_icon_files', '_remove_override_icons', '_box_icon_override', '_box_icon_effective', '_convert_icon_bytes_to_png', '_apply_custom_icon_bytes', '_apply_custom_icon', '_pick_image_file', '_badge_icon', '_find_icon_in_container', '_monogram_icon', '_store_state_icon', '_extract_package_icon', '_package_homepage_url', '_fetch_package_site_icon', '_resolve_package_card_icon']
