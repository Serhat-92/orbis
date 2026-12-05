"""Teknoloji adlarının kanonik biçimi (spec 7.5).

``Apache httpd``, ``Apache``, ``apache2`` → ``apache-httpd``.
"""

from __future__ import annotations

import re

ALIASES: dict[str, str] = {
    "apache": "apache-httpd",
    "apache-httpd": "apache-httpd",
    "apache2": "apache-httpd",
    "httpd": "apache-httpd",
    "apache-http-server": "apache-httpd",
    "nginx": "nginx",
    "openresty": "openresty",
    "microsoft-iis": "microsoft-iis",
    "iis": "microsoft-iis",
    "microsoft-httpapi": "microsoft-httpapi",
    "lighttpd": "lighttpd",
    "caddy": "caddy",
    "jetty": "jetty",
    "eclipse-jetty": "jetty",
    "tomcat": "apache-tomcat",
    "apache-tomcat": "apache-tomcat",
    "apache-coyote": "apache-tomcat",
    "php": "php",
    "wordpress": "wordpress",
    "drupal": "drupal",
    "joomla": "joomla",
    "jquery": "jquery",
    "bootstrap": "bootstrap",
    "react": "react",
    "express": "express",
    "node.js": "nodejs",
    "nodejs": "nodejs",
    "python": "python",
    "werkzeug": "werkzeug",
    "simplehttp": "python-simplehttp",
    "gunicorn": "gunicorn",
    "openssh": "openssh",
    "ubuntu": "ubuntu",
    "debian": "debian",
    "cloudflare": "cloudflare",
    "grafana": "grafana",
    "jenkins": "jenkins",
}

# "Apache/2.4.41 (Ubuntu)" → ("Apache", "2.4.41")
_SERVER_RE = re.compile(r"^\s*([A-Za-z][\w .+-]*?)(?:/([0-9][\w.+-]*))?(?:\s.*)?$")


def normalize_technology(name: str) -> str:
    key = re.sub(r"[\s_]+", "-", name.strip().lower())
    key = re.sub(r"[^a-z0-9.+-]", "", key).strip("-")
    return ALIASES.get(key, key)


def split_server_header(value: str) -> tuple[str, str | None]:
    """``Server`` başlığından ad ve sürüm."""
    m = _SERVER_RE.match(value)
    if not m:
        return value.strip(), None
    return m.group(1).strip(), m.group(2)
