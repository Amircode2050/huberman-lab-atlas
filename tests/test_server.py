"""
Regression tests for the local server's request checks.

    python tests/test_server.py          (or: python -m pytest tests)

No network and no corpus needed: a real server runs on a free local port.
"""
import http.client, os, sys, threading, types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import huberman_agent as agent

agent.search_query = lambda q, k: {"q": q, "k": k}   # the checks under test run before search
SERVER = agent.HTTPServer(("127.0.0.1", 0), agent.Handler)
PORT = SERVER.server_address[1]
threading.Thread(target=SERVER.serve_forever, daemon=True).start()


def req(path, method="GET", host=None, headers=None, body=None):
    agent.allow_port(PORT)
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)  # a hang fails the test
    c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    c.putheader("Host", host or f"127.0.0.1:{PORT}")
    for k, v in (headers or {}).items():
        c.putheader(k, v)
    c.endheaders(body)
    r = c.getresponse()
    out = (r.status, r.getheader("X-Content-Type-Options"), r.read())
    c.close()
    return out


def test_default_and_custom_port_hosts():
    ok = lambda h: agent.Handler._local(types.SimpleNamespace(headers=h))
    agent.allow_port(8766)
    assert ok({"Host": "localhost:8766"}) and ok({"Host": "127.0.0.1:8766", "Origin": "http://127.0.0.1:8766"})
    assert not ok({"Host": "localhost:9000"})
    agent.allow_port(9000)
    assert ok({"Host": "localhost:9000", "Origin": "http://localhost:9000"})
    assert not ok({"Host": "localhost:8766"})


def test_local_page_is_served():
    assert req("/api/meta")[0] == 200
    assert req("/api/meta", host=f"localhost:{PORT}")[0] == 200


def test_foreign_host_and_origin_are_refused():
    assert req("/api/ask?q=sleep", host="attacker.example")[0] == 403                    # DNS rebinding
    assert req("/api/ask?q=sleep", headers={"Origin": "https://attacker.example"})[0] == 403  # cross-site


def test_bad_input_is_refused_promptly():
    assert req("/api/ask?q=sleep&k=abc")[0] == 400
    status, _, body = req("/api/ask?q=" + "a" * 2000)
    assert status == 200 and b'"q": "' + b"a" * 500 + b'"' in body
    assert req("/api/ask", "POST", headers={"Content-Length": "-1"})[0] == 501           # no POST endpoint


def test_failed_search_returns_a_clean_error():
    def broken(q, k):
        raise RuntimeError("C:/private/path")
    good, agent.search_query = agent.search_query, broken
    try:
        status, _, body = req("/api/ask?q=sleep")
    finally:
        agent.search_query = good
    assert status == 500 and b"Search failed" in body and b"private" not in body


def test_every_response_says_nosniff():
    for path in ("/", "/api/meta", "/nothing-here", "/api/ask?k=abc"):
        assert req(path)[1] == "nosniff", path
    assert req("/", host="attacker.example")[1] == "nosniff"


def test_static_files_never_leave_the_static_folder():
    assert req("/static/fonts.css")[0] == 200
    for p in ("/static/../huberman_agent.py", "/static/..\\huberman_agent.py",
              "/static/fonts/../../huberman_agent.py", "/static/..%2fhuberman_agent.py"):
        assert req(p)[0] == 404, p


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"{len(tests)} passed")
