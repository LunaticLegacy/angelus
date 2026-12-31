#!/usr/bin/env python3
"""Audit frontend i18n coverage and generate the settings-page report."""
from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "frontend" / "static"
TEMPLATE_DIR = ROOT / "frontend" / "templates"
TEMPLATES = sorted(TEMPLATE_DIR.glob("*.html"))
OUTPUT = STATIC / "i18n-coverage.js"
LOCALE_DIR = STATIC / "locales"
LOCALE_NAMES = ("zh-CN", "en")

CJK_RE = re.compile(r"[\u3400-\u9fff]")
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$")
DYNAMIC_PREFIXES = (
 "agentEditor.",
 "callReader.",
 "contextReader.",
 "agentIdentity.",
 "agentTasks.",
 "models.",
 "context.",
 "settings.contextHandlers.",
 "tools.",
 "slash.",
)
VOID_TAGS = {
 "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
 "meta", "param", "source", "track", "wbr",
}
TEXT_ATTRS = (
 ("placeholder", "data-i18n-placeholder", False),
 ("title", "data-i18n-title", True),
 ("aria-label", "data-i18n-aria-label", True),
)
LETTER_RE = re.compile(r"[A-Za-z\u3400-\u9fff]")

def read_locales():
 locales = {}
 for name in LOCALE_NAMES:
  path = LOCALE_DIR / (name + ".json")
  locales[name] = json.loads(path.read_text(encoding="utf-8"))
 errors = []
 base_keys = set(locales[LOCALE_NAMES[0]])
 for name in LOCALE_NAMES[1:]:
  keys = set(locales[name])
  missing = sorted(base_keys - keys)
  extra = sorted(keys - base_keys)
  if missing:
   errors.append(name + ".json missing keys: " + ", ".join(missing[:10]))
  if extra:
   errors.append(name + ".json extra keys: " + ", ".join(extra[:10]))
 for name, messages in locales.items():
  empty = sorted(key for key, value in messages.items() if not str(value).strip())
  if empty:
   errors.append(name + ".json has empty values: " + ", ".join(empty[:10]))
 return locales, errors

def i18n_runtime_ids():
 source = (STATIC / "i18n.js").read_text(encoding="utf-8")
 ids = set(re.findall(r'setText\(\s*"#([A-Za-z][\w-]*)"', source))
 ids.update(re.findall(r'setAttribute\(\s*"#([A-Za-z][\w-]*)"', source))
 bindings = re.search(r"const textBindings = \{(.*?)\n \};", source, re.S)
 if bindings:
  ids.update(re.findall(r'"#([A-Za-z][\w-]*)"\s*:', bindings.group(1)))
 return ids

class TemplateScanner(HTMLParser):
 def __init__(self, runtime_ids, file="templates/index.html"):
  super().__init__(convert_charrefs=True)
  self.runtime_ids = runtime_ids
  self.file = file
  self.stack = []
  self.uncovered = []
  self.covered =0
  self.dynamic_covered =0

 def inside_skipped(self):
  return any(item["tag"] in ("script", "style") for item in self.stack)

 def inside_language_select(self):
  return any(item["id"] == "settings-language" for item in self.stack)

 def record(self, kind, text):
  line, _ = self.getpos()
  self.uncovered.append({
   "file": self.file,
   "line": line,
   "kind": kind,
   "text": " ".join(text.split())[:120],
  })

 def scan_attrs(self, values, node):
  if self.inside_skipped() or self.inside_language_select():
   return
  for attr_name, i18n_attr, always in TEXT_ATTRS:
   text = values.get(attr_name, "")
   if not (CJK_RE.search(text) or (always and LETTER_RE.search(text))):
    continue
   if values.get(i18n_attr):
    self.covered +=1
   elif node["runtime"]:
    self.dynamic_covered +=1
   else:
    self.record("attr:" + attr_name, text)

 def handle_starttag(self, tag, attrs):
  values = {name: value or "" for name, value in attrs}
  node = {
   "tag": tag,
   "id": values.get("id", ""),
   "i18n": values.get("data-i18n", ""),
   "runtime": values.get("id", "") in self.runtime_ids,
  }
  self.stack.append(node)
  if tag in VOID_TAGS:
   self.scan_attrs(values, node)
   self.stack.pop()
  elif tag not in ("script", "style"):
   self.scan_attrs(values, node)

 def handle_startendtag(self, tag, attrs):
  self.handle_starttag(tag, attrs)
  if self.stack and self.stack[-1]["tag"] == tag and tag not in VOID_TAGS:
   self.stack.pop()

 def handle_endtag(self, tag):
  for index in range(len(self.stack) -1, -1, -1):
   if self.stack[index]["tag"] == tag:
    del self.stack[index:]
    break

 def handle_data(self, data):
  if not CJK_RE.search(data) or self.inside_skipped() or self.inside_language_select():
   return
  if not self.stack:
   self.record("text", data)
   return
  if any(item["i18n"] for item in self.stack):
   self.covered +=1
  elif any(item["runtime"] for item in self.stack):
   self.dynamic_covered +=1
  else:
   self.record("text", data)

def extract_js_literals(source):
 """Return (line, decoded_literal) for every JS string/template literal."""
 literals = []
 n = len(source)

 def record(position, text):
  line = source.count("\n",0, position) +1
  literals.append((line, text))

 def read_escape(index):
  if index +1 >= n:
   return "", index +1
  nxt = source[index +1]
  mapped = {"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt)
  return mapped, index +2

 def read_quote(index, quote):
  index +=1
  buffer = []
  while index < n:
   char = source[index]
   if char == "\\":
    mapped, index = read_escape(index)
    buffer.append(mapped)
    continue
   if char == quote:
    return "".join(buffer), index +1
   buffer.append(char)
   index +=1
  return "".join(buffer), index

 def skip_line_comment(index):
  while index < n and source[index] != "\n":
   index +=1
  return index

 def skip_block_comment(index):
  index +=2
  while index +1 < n and not (source[index] == "*" and source[index +1] == "/"):
   index +=1
  return index +2 if index +1 < n else n

 def scan_expression(index):
  depth =1
  nested = []
  while index < n:
   char = source[index]
   if char == "/" and index +1 < n and source[index +1] == "/":
    index = skip_line_comment(index)
    continue
   if char == "/" and index +1 < n and source[index +1] == "*":
    index = skip_block_comment(index)
    continue
   if char in ("'", '"'):
    position = index
    text, index = read_quote(index, char)
    nested.append((position, text))
    continue
   if char == "`":
    position = index
    text, index, nested_templates = read_template(index)
    nested.append((position, text))
    nested.extend(nested_templates)
    continue
   if char == "{":
    depth +=1
    index +=1
    continue
   if char == "}":
    depth -=1
    index +=1
    if depth ==0:
     break
    continue
   index +=1
  return index, nested

 def read_template(index):
  index +=1
  chunks = []
  buffer = []
  inner_literals = []
  while index < n:
   char = source[index]
   if char == "\\":
    mapped, index = read_escape(index)
    buffer.append(mapped)
    continue
   if char == "`":
    chunks.append("".join(buffer))
    return "".join(chunks), index +1, inner_literals
   if char == "$" and index +1 < n and source[index +1] == "{":
    chunks.append("".join(buffer))
    buffer = []
    index +=2
    index, nested = scan_expression(index)
    inner_literals.extend(nested)
    chunks.append(" ")
    continue
   buffer.append(char)
   index +=1
  chunks.append("".join(buffer))
  return "".join(chunks), index, inner_literals

 index =0
 while index < n:
  char = source[index]
  if char == "/" and index +1 < n and source[index +1] == "/":
   index = skip_line_comment(index)
   continue
  if char == "/" and index +1 < n and source[index +1] == "*":
   index = skip_block_comment(index)
   continue
  if char in ("'", '"'):
   position = index
   text, index = read_quote(index, char)
   record(position, text)
   continue
  if char == "`":
   position = index
   text, index, nested = read_template(index)
   record(position, text)
   for nested_position, nested_text in nested:
    record(nested_position, nested_text)
   continue
  index +=1
 return literals

def runtime_js_files():
 files = []
 for path in sorted(STATIC.rglob("*.js")):
  if "locales" in path.parts or "vendor" in path.parts:
   continue
  if path.name.endswith(".test.js") or path.name == "i18n-coverage.js":
   continue
  files.append(path)
 return files

def area_for(relative):
 if relative == "templates/index.html":
  return "template"
 if "plugin-mcp-settings-controller" in relative:
  return "pluginMcp"
 if "external-agent-hub-view" in relative or relative.endswith("external-agents.js"):
  return "externalHub"
 if "notes-view" in relative or "note-index-settings" in relative:
  return "notes"
 shell_tokens = (
  "app-shell-controller", "session-dialogs-controller",
  "session-pane-controller", "pane-manager-controller",
  "agent-state-controller", "session-controller", "run-stream-controller", "run-controller", "stream-controller",
  "workspace-controller", "navigation-panel", "session-list",
 )
 if any(token in relative for token in shell_tokens):
  return "shell"
 chat_tokens = (
  "chat-view", "composer", "image-composer", "file-composer",
  "task-plan-view", "slash", "trace-view", "agent-workspace",
  "agent-graph-view", "agent-identity", "context-reader", "call-reader",
 )
 if any(token in relative for token in chat_tokens):
  return "chat"
 runtime_tokens = (
  "runtime/", "ui/", "settings-shell-controller", "connector",
  "model-picker", "plugin", "mcp", "app.js", "app-loader.js", "plugins.js",
 )
 if any(token in relative for token in runtime_tokens):
  return "runtime"
 return "other"

def build_report():
 locales, errors = read_locales()
 keys = set(locales[LOCALE_NAMES[0]])
 runtime_ids = i18n_runtime_ids()

 template_uncovered = []
 template_covered = 0
 template_dynamic = 0
 template_attrs = set()
 template_file_counts = {}
 for template_path in TEMPLATES:
  relative_template = str(template_path.relative_to(ROOT / "frontend"))
  scanner_file = TemplateScanner(runtime_ids, relative_template)
  scanner_file.feed(template_path.read_text(encoding="utf-8"))
  scanner_file.close()
  template_uncovered += scanner_file.uncovered
  template_covered += scanner_file.covered
  template_dynamic += scanner_file.dynamic_covered
  template_attrs.update(re.findall(
   r'data-i18n(?:-placeholder|-title|-aria-label)?="([^"]+)"',
   template_path.read_text(encoding="utf-8"),
  ))
  if scanner_file.uncovered:
   template_file_counts[relative_template] = len(scanner_file.uncovered)
 scanner = type("Scan", (), {"uncovered": template_uncovered,
   "covered": template_covered, "dynamic_covered": template_dynamic})()
 for key in sorted(template_attrs):
  if key not in keys:
   errors.append("template references missing locale key: " + key)

 used_keys = {key for key in template_attrs if key in keys}
 literal_keys = set()
 missing_literal_keys = set()
 js_findings = []

 for path in runtime_js_files():
  relative = str(path.relative_to(STATIC))
  source = path.read_text(encoding="utf-8")
  for match in re.finditer(r'\bt\(\s*["\']([^"\']+)["\']', source):
   key = match.group(1)
   if key in keys:
    used_keys.add(key)
    literal_keys.add(key)
   elif KEY_RE.match(key):
    missing_literal_keys.add(key)
  for line, text in extract_js_literals(source):
   if KEY_RE.match(text) and text in keys:
    used_keys.add(text)
    literal_keys.add(text)
   if CJK_RE.search(text) and relative != "i18n.js":
    js_findings.append({
     "file": relative,
     "line": line,
     "area": area_for(relative),
     "text": " ".join(text.split())[:160],
    })
  for prefix in DYNAMIC_PREFIXES:
   if prefix in source:
    used_keys.update(key for key in keys if key.startswith(prefix))

 for key in sorted(missing_literal_keys):
  errors.append("js references missing locale key: " + key)

 uncovered_template = len(scanner.uncovered)
 uncovered_script = len(js_findings)
 uncovered = uncovered_template + uncovered_script
 covered = len(used_keys)
 total = covered + uncovered
 percent = round(covered *100 / total,1) if total else 0.0

 file_counts = {}
 for finding in js_findings:
  name = finding["file"]
  file_counts[name] = file_counts.get(name,0) +1
 file_counts.update(template_file_counts)

 area_order = ["shell", "externalHub", "pluginMcp", "notes", "chat", "runtime", "other", "template"]
 areas = {area:0 for area in area_order}
 for finding in js_findings:
  areas[finding["area"]] +=1
 areas["template"] += uncovered_template
 area_rows = [
  {"id": area, "count": areas[area]}
  for area in area_order
  if areas.get(area)
 ]
 area_rows.sort(key=lambda row: (-row["count"], row["id"]))

 top_files = [
  {"file": name, "count": count}
  for name, count in sorted(file_counts.items(), key=lambda item: (-item[1], item[0]))
  if count
 ]

 locale_report = {}
 for name in LOCALE_NAMES:
  messages = locales[name]
  translated = sum(1 for key in keys if str(messages.get(key, "")).strip())
  locale_report[name] = {
   "translated": translated,
   "total": len(keys),
   "percent": round(translated *100 / len(keys),1) if keys else 0.0,
  }

 samples = scanner.uncovered[:8]
 samples += [
  {"file": item["file"], "line": item["line"], "text": item["text"]}
  for item in js_findings[:8]
 ]
 report = {
  "schema":1,
  "generatedBy": "scripts/check_i18n_coverage.py",
  "overall": {
   "percent": percent,
   "displayPercent": int(round(percent)),
   "covered": covered,
   "uncovered": uncovered,
   "total": total,
   "uncoveredTemplate": uncovered_template,
   "uncoveredScript": uncovered_script,
   "templateCovered": scanner.covered,
   "templateRuntimeCovered": scanner.dynamic_covered,
  },
  "keys": {
   "total": len(keys),
   "used": covered,
   "unused": len(keys - used_keys),
   "literal": len(literal_keys),
  },
  "locales": locale_report,
  "areas": area_rows,
  "topFiles": top_files[:16],
 "files": top_files,
  "unfinished": {
   "total": uncovered,
   "template": uncovered_template,
   "script": uncovered_script,
   "areas": area_rows,
  },
  "samples": samples,
 }
 return report, errors

def render_module(report):
 body = json.dumps(report, ensure_ascii=False, indent=2)
 return (
  "/** Generated by scripts/check_i18n_coverage.py; do not edit directly. */\n"
  "export default " + body + ";\n"
 )

def main(argv):
 check_mode = "--check" in argv
 report, errors = build_report()
 if errors:
  print("\n".join("ERROR: " + error for error in errors), file=sys.stderr)
  return 1
 rendered = render_module(report)
 if check_mode:
  if not OUTPUT.exists():
   print("ERROR: missing generated report: " + str(OUTPUT.relative_to(ROOT)), file=sys.stderr)
   return 1
  current = OUTPUT.read_text(encoding="utf-8")
  if current != rendered:
   print("ERROR: frontend/static/i18n-coverage.js is stale; run scripts/check_i18n_coverage.py", file=sys.stderr)
   return 1
  print("i18n coverage check passed")
  return 0
 OUTPUT.write_text(rendered, encoding="utf-8")
 overall = report["overall"]
 print(
  "i18n coverage: " + str(overall["percent"]) + "% "
  "(" + str(overall["covered"]) + "/" + str(overall["total"]) + " UI text units); "
  "uncovered template=" + str(overall["uncoveredTemplate"]) +
  ", script=" + str(overall["uncoveredScript"])
 )
 print("areas: " + ", ".join(row["id"] + "=" + str(row["count"]) for row in report["areas"]))
 for row in report["topFiles"][:12]:
  print(" " + str(row["count"]).rjust(4) + " " + row["file"])
 print("wrote " + str(OUTPUT.relative_to(ROOT)))
 return 0

if __name__ == "__main__":
 raise SystemExit(main(sys.argv[1:]))
