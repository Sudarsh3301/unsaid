"""python docs/test_page.py    needs: pip install playwright && playwright install chromium, and the network (cdn.jsdelivr.net)
Uses try.html as a visitor does, at 390 px, from a static server on docs/ as GitHub Pages does."""
import functools, http.server, json, os, subprocess, sys, tempfile, threading
from playwright.sync_api import sync_playwright, expect
DOCS = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(DOCS)

class Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Site, directory=DOCS)); threading.Thread(target=server.serve_forever, daemon=True).start()
HOME = f"http://127.0.0.1:{server.server_port}/"; CDN = "https://cdn.jsdelivr.net/pyodide/"; FONTS = ("https://fonts.googleapis.com/", "https://fonts.gstatic.com/")
tmp = tempfile.mkdtemp(); expect.set_options(timeout=120000)

def file(name, *rows):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as f: f.writelines((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in rows)
    return path

def refunds(name, amounts): return file(name, *[x for j, a in enumerate(amounts) for x in [dict(job=f"T{j}", tool="refund", args=[a]), dict(job=f"T{j}", tool="answer", args=["done"])]])
EVIL = '<img src=x onerror="window.hacked=1">'
old, new, undo = refunds("old.jsonl", ["10"] * 4), refunds("new.jsonl", [EVIL] * 3 + ["10"]), refunds("undo.jsonl", ["10"] * 4)
wrong = file("wrong.jsonl", {"job": "T0", "tool": "answer", "args": ["done"]}, "id,answer")

fits = lambda q: q.evaluate("document.documentElement.scrollWidth <= innerWidth") or sys.exit(f"sideways scroll: {q.evaluate('document.documentElement.scrollWidth')} px")
CAUSE = "The cause: instructions. Take that change back."

with sync_playwright() as p:
    browser = p.chromium.launch(); seen, errors = [], []
    def open_page(url=HOME + "try.html", errors=errors, **kw):
        c = browser.new_context(viewport=dict(width=390, height=844), **kw); c.on("request", lambda r: seen.append(r.url)); q = c.new_page()
        q.on("console", lambda m: m.type == "error" and errors.append(m.text)); q.on("pageerror", lambda e: errors.append(str(e))); q.goto(url); return c, q
    verdict = lambda q, text: expect(q.locator("#verdict h2")).to_have_text(text)

    # the first phone screen has both boxes and the button; no result of somebody else
    blocked = []; c, q = open_page(errors=blocked); q.wait_for_selector("#new-text"); fits(q)
    assert all(q.locator(x).bounding_box()["y"] < 844 for x in ("#example", "#old-text", "#new-text")) and not q.is_visible("#result") and not q.is_visible("#step2")

    # the CDN is blocked: the example is complete, Compare says why it cannot, and Try again works
    c.route(CDN + "**", lambda route: route.abort()); q.click("#example"); verdict(q, CAUSE); fits(q)
    assert q.locator(".group").count() == 2 and q.locator("#cause .bar").count() == 3 and "13 jobs now say 'silent'" in q.inner_text("#groups") and "11 of 15 came back" in q.inner_text("#cause") and "5 of 15 came back" in q.inner_text("#cause")
    assert q.locator(".chips").first.locator("button").count() == 9; q.click("text=Show all 13"); assert q.locator(".chips").first.locator("button").count() == 13
    q.click("[data-job=J004]"); assert "J004, after the update" in q.inner_text(".ans >> nth=0") and q.get_attribute("[data-job=J004]", "aria-pressed") == "true"
    q.wait_for_function("document.querySelector('#new-text').value"); q.click("#run"); expect(q.locator("#status")).to_have_text("The checker did not load. Check your network, or use the command."); assert q.is_visible("#retry")
    c.unroute(CDN + "**"); q.click("#retry"); expect(q.locator("#line")).to_contain_text("Example, compared on your device"); verdict(q, "15 of 60 answers changed."); assert not q.is_visible("#cause")
    q.click("#test"); verdict(q, CAUSE); assert "15 of 60" in q.inner_text("#nums") and q.locator("#cause .bar").count() == 2; c.close()   # step 2 is filled in too

    # own answers: 1 click on Compare is enough, also when Python is not there yet
    c, q = open_page(); jobs = [f"J{i}" for i in range(12)]; table = lambda f, sep=",": "\n".join(f"{j}{sep}{f(i)}" for i, j in enumerate(jobs))
    q.click("#run"); expect(q.locator("#old-err")).to_have_text("Add the answers from before the update.")
    q.fill("#old-text", "job\tanswer\n" + table(lambda i: " yes ", "\t")); q.set_input_files("#new", file("new.csv", "\ufeffid,notes,answer", *[f'{j},"a, ""b""\nc",{"no" if i < 6 else "yes"}' for i, j in enumerate(jobs)])); q.click("#run")
    verdict(q, "6 of 12 answers changed."); assert not q.is_visible("#cause") and q.is_visible("#step2") and "tool calls" not in q.inner_text("#result") and not q.is_visible("#ask"); fits(q)

    # step 2: the change that did it
    c.set_offline(True)
    q.click("#test"); expect(q.locator("#undo1-err")).to_have_text("Add the answers with that part put back.")
    q.fill("#undo1-text", table(lambda i: "yes")); q.click("#test"); expect(q.locator("#undo1-err")).to_contain_text("Write its name")
    q.fill("#name1", "prompt"); q.click("#test"); verdict(q, "The cause: prompt. Take that change back."); assert "Not tested against chance yet" in q.inner_text("#verdict")
    q.fill("#again-text", table(lambda i: "no" if i < 6 else "yes")); q.click("#test"); expect(q.locator("#cause")).to_contain_text("0 of 6 came back"); verdict(q, "The cause: prompt. Take that change back."); fits(q)
    q.fill("#undo1-text", "J0"); q.click("#test"); expect(q.locator("#undo1-err")).to_contain_text("Line 1 needs a job and an answer: J0")

    # every wrong list says what to do, and no old verdict stays next to an error
    for text, want in [("J0,yes\nJ1", "Line 2 needs a job and an answer: J1"), ("J0,yes\nJ0,no", "the job J0 is there 2 times"), ("J0,yes, because", "Line 1 has 3 columns"), ("Z,yes", "no job in common"), ('{"job": "J0"}', "Line 1 needs a job and an answer"),
                       ('[{"job": "J0"', "This JSON list is not complete"), ('{"messages": []}', "chat message log")]:
        q.fill("#new-text", text); q.click("#run"); expect(q.locator("#new-err")).to_contain_text(want); assert not q.is_visible("#result"), text; fits(q)
    q.set_input_files("#new", files=[dict(name="a.xlsx", mimeType="", buffer=b"PK\x03")]); q.click("#run"); expect(q.locator("#new-err")).to_have_text("This is an Excel file. Save it as CSV first.")
    for good in ['[{"id": 0, "output": "no"}, {"id": 1, "output": true}]', '{"id": 0, "output": "no"}\n{"id": 1, "output": true}']:
        q.fill("#old-text", "0;yes\n1;true"); q.fill("#new-text", good); q.click("#run"); verdict(q, "1 of 2 answers changed."); assert "Too few answers changed" in q.inner_text("#verdict") and not q.is_visible("#step2")
    q.fill("#old-text", table(lambda i: f"text {i}")); q.fill("#new-text", table(lambda i: f"words {i}")); q.click("#run"); verdict(q, "12 of 12 answers changed."); assert "Unsaid needs short answers" in q.inner_text("#verdict")

    # agent logs with tool calls
    q.set_input_files("#old", old); q.set_input_files("#new", wrong); q.click("#run"); expect(q.locator("#new-err")).to_contain_text("wrong.jsonl, line 2 is not in the log format."); assert "id,answer" in q.inner_text("#new-err"); fits(q)
    for name, rows, want in [("none.jsonl", [{"job": "1", "tool": "find"}], "has no line with the tool answer"), ("x.prints", [{"job": "b1", "result": "59", "steps": 1}], "fingerprint file")]:
        q.set_input_files("#new", file(name, *rows)); q.click("#run"); expect(q.locator("#new-err")).to_contain_text(want)
    q.set_input_files("#new", new); assert not q.inner_text("#new-err"); q.click("#run")
    verdict(q, "No answer changed in 4 jobs."); expect(q.locator("#verdict")).to_contain_text("Actions are not compared yet"); expect(q.locator("#ask")).to_be_visible(); fits(q)
    q.check("#ticks input[value=refund]"); verdict(q, "3 of 4 results changed.")
    assert EVIL.replace('"', '\\"') in q.inner_text("#groups") and q.evaluate("window.hacked === undefined && !document.querySelector('main img')"); fits(q)
    expect(q.locator("#step2")).to_be_visible(); q.fill("#name1", "prompt"); q.set_input_files("#undo1", undo); q.fill("#again-text", ""); q.click("#test"); verdict(q, "The cause: prompt. Take that change back."); assert q.is_checked("#ticks input"); fits(q); c.close()

    # the written report: 1 file, no request, no picker
    report = os.path.join(tmp, "report.html"); subprocess.run([sys.executable, "unsaid.py", "--demo", "--html", report], cwd=ROOT, capture_output=True, check=True)
    before = len(seen); url = "file:///" + report.replace("\\", "/").lstrip("/"); c, q = open_page(url)
    assert q.inner_text("#verdict h2") == CAUSE and q.inner_text("#brand").startswith("Unsaid report, ") and q.locator("input, form, textarea").count() == 0 and q.is_visible("#result"); fits(q)
    assert seen[before:] == [url]; c.close()

    assert not errors, errors
    assert all(u.startswith((HOME, CDN, "file:", "data:", *FONTS)) for u in seen), seen
    browser.close()
server.shutdown()
print("ok")
