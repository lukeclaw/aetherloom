#!/usr/bin/env python3
"""
Simple MLX connectivity checker.
Usage: python rpg_framework/check_mlx.py --url http://10.0.0.18:8080 --key mlx
"""
import argparse
import sys
import json

try:
    import requests
except Exception:
    print("The 'requests' package is required. Install with: pip install requests", file=sys.stderr)
    sys.exit(2)

ENDPOINTS = ["/", "/v1/health", "/v1/models", "/v1/chat/completions"]


def short(s, n=800):
    return s if len(s) <= n else s[:n] + "..."


def check(base_url, api_key, timeout=5):
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    base = base_url.rstrip("/")
    for ep in ENDPOINTS:
        url = base + ep
        try:
            if ep == "/v1/chat/completions":
                payload = {
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 1
                }
                r = requests.post(url, headers={**headers, "Content-Type": "application/json"}, json=payload, timeout=timeout)
            else:
                r = requests.get(url, headers=headers, timeout=timeout)
            print(f"{url} -> {r.status_code} {r.reason}")
            ct = r.headers.get('Content-Type','')
            print(f"Content-Type: {ct}")
            print(short(r.text))
        except requests.exceptions.RequestException as e:
            print(f"{url} -> ERROR: {e}", file=sys.stderr)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--url', default='http://10.0.0.18:8080')
    p.add_argument('--key', default='mlx')
    p.add_argument('--timeout', type=float, default=5.0)
    args = p.parse_args()
    check(args.url, args.key, timeout=args.timeout)
