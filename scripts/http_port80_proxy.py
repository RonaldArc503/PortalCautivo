from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import logging
import sys


LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 80
UPSTREAM_HOST = "127.0.0.1"
UPSTREAM_PORT = 8000
HOP_BY_HOP_HEADERS = {
    "connection",
    "content-length",
    "date",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "server",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.proxy_request()

    def do_POST(self):
        self.proxy_request()

    def do_HEAD(self):
        self.proxy_request()

    def proxy_request(self):
        body_length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(body_length) if body_length else None

        headers = {
            key: value
            for key, value in self.headers.items()
            if key.lower() not in HOP_BY_HOP_HEADERS
        }
        headers["Host"] = self.headers.get("Host", f"{UPSTREAM_HOST}:{UPSTREAM_PORT}")
        headers["X-Forwarded-Proto"] = "http"
        headers["X-Forwarded-For"] = self.client_address[0]
        headers["X-Real-IP"] = self.client_address[0]

        try:
            connection = HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=30)
            connection.request(self.command, self.path, body=body, headers=headers)
            response = connection.getresponse()
            response_body = response.read()
        except OSError as exc:
            logging.exception("Proxy request failed: %s", exc)
            self.send_error(502, "Portal upstream is not available")
            return
        finally:
            try:
                connection.close()
            except UnboundLocalError:
                pass

        self.send_response(response.status, response.reason)
        for key, value in response.getheaders():
            if key.lower() not in HOP_BY_HOP_HEADERS:
                self.send_header(key, value)
        self.send_header("Content-Length", str(len(response_body)))
        self.end_headers()

        if self.command != "HEAD":
            self.wfile.write(response_body)

    def log_message(self, format, *args):
        logging.info("%s - %s", self.client_address[0], format % args)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), ProxyHandler)
    logging.info(
        "Forwarding http://%s:%s to http://%s:%s",
        LISTEN_HOST,
        LISTEN_PORT,
        UPSTREAM_HOST,
        UPSTREAM_PORT,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logging.info("Stopping proxy")
        server.server_close()
        sys.exit(0)


if __name__ == "__main__":
    main()
