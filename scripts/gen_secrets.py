#!/usr/bin/env python3
"""Print fresh random values for the secrets the API needs. Nothing is written to disk.

    python scripts/gen_secrets.py

Copy each value into Vercel (Settings -> Environment Variables) or your local .env.
TUNNEL_SECRET must also be pasted into deploy/caddy/Caddyfile on the Odoo PC.
"""
import secrets

LENGTHS = {
    "JWT_SECRET": 48,     # the app refuses to start in production below 32 characters
    "TUNNEL_SECRET": 40,  # the app refuses to start on Vercel below 32 characters
    "CRON_SECRET": 24,    # the app refuses to start on Vercel below 16 characters
}


def generate() -> dict[str, str]:
    return {name: secrets.token_urlsafe(n) for name, n in LENGTHS.items()}


if __name__ == "__main__":
    for name, value in generate().items():
        print(f"{name}={value}")
