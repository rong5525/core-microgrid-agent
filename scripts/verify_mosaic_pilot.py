"""Verify pilot evidence and optionally check the local or HTTPS reviewer login."""
from __future__ import annotations

import argparse
import ipaddress
import json
import socket
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def verify_evidence():
    report_path = ROOT / "docs/mosaic/report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["experiment"] == "MOSAIC-PILOT-01"
    language = report["language"]
    assert len(language["patterns"]) == 7 and len(language["held_out"]) == 28
    assert language["verified_augmentation_labels"] > 0
    for key, count in language["scores"].items():
        assert count == sum(row[key] == row["expected"] for row in language["held_out"])
    assert language["feedback"]["approved"]
    assert all(language["feedback"]["gate_checks"].values())
    assert {c["kind"] for c in language["feedback"]["cases"]} == {"descriptive", "public_alias"}
    assert len(language["feedback"]["cases"]) == 8
    scoped = language["feedback"]["scoped"]
    assert len(scoped["approved_tags"]) >= 2
    assert len(scoped["cases"]) == len(scoped["approved_tags"]) + 4
    assert all(c["context_loaded"] == (c["kind"] == "public_alias") for c in scoped["cases"])
    assert all(c["before"] == c["after"] for c in scoped["cases"] if c["kind"] == "descriptive")
    numerical = report["numerical"]
    assert numerical["train"] + numerical["test"] == numerical["provenance"]["runs"] == 224
    assert numerical["provenance"]["max_power_balance_error_kw"] < 1e-8
    assert len(numerical["references"]) == 7
    assert all(len(c["import_trace_kw"]) == len(numerical["time_h"]) for c in numerical["references"])
    print("EVIDENCE_OK Teacher/student and feedback, actual Simulink labels and MLP holdout", flush=True)
    return report_path.read_bytes()


def verify_login(base, expected_report, edge_ip=None):
    target = urlsplit(base)
    if target.scheme == "https":
        connect = HTTPSConnection
    elif target.scheme == "http" and target.hostname in {"127.0.0.1", "localhost"}:
        connect = HTTPConnection
    else:
        raise ValueError("The reviewer login requires localhost or HTTPS.")
    if edge_ip is not None:
        if target.scheme != "https":
            raise ValueError("A DNS override is supported for HTTPS verification only.")
        edge_ip = str(ipaddress.ip_address(edge_ip))

    def request(method, route, body=None, cookie=None):
        conn = connect(target.hostname, target.port, timeout=15)
        if edge_ip is not None:
            # Connect to the independently resolved edge IP while preserving TLS hostname verification.
            conn._create_connection = lambda address, *args: socket.create_connection((edge_ip, address[1]), *args)
        headers = {"Content-Type": "application/json"}
        if cookie is not None:
            headers["Cookie"] = cookie
        try:
            conn.request(method, route, body=body, headers=headers)
            resp = conn.getresponse()
            return resp.status, resp.read(), resp.getheader("Set-Cookie", "")
        finally:
            conn.close()

    status, page, _ = request("GET", "/")
    assert status == 200 and b"Reviewer access" in page
    assert request("GET", "/mosaic/report.json")[0] == 401
    assert request("GET", "/mosaic/")[0] == 401
    assert request("POST", "/api/upload")[0] == 404
    bad_login = json.dumps({"username": "mosaic-reviewer", "password": "invalid-test"})
    assert request("POST", "/api/login", bad_login)[0] == 401
    credentials = (ROOT / "runtime/mosaic_pilot/reviewer-access.json").read_text(encoding="utf-8")
    status, _, session = request("POST", "/api/login", credentials)
    assert status == 200 and "HttpOnly" in session and "SameSite=Strict" in session
    if target.scheme == "https":
        assert "; Secure" in session
    cookie = session.split(";", 1)[0]
    assert request("GET", "/mosaic/", cookie=cookie)[0] == 200
    status, payload, _ = request("GET", "/mosaic/report.json", cookie=cookie)
    assert status == 200 and payload == expected_report
    assert request("POST", "/api/logout", cookie=cookie)[0] == 200
    assert request("GET", "/mosaic/report.json", cookie=cookie)[0] == 401
    print("LOGIN_OK Real reviewer credential, protected report, logout and cookie attributes", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewer-url")
    parser.add_argument("--edge-ip")
    args = parser.parse_args()
    expected = verify_evidence()
    if args.reviewer_url:
        verify_login(args.reviewer_url, expected, args.edge_ip)


if __name__ == "__main__":
    main()
