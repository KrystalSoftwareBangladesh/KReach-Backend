"""The real connection code against a local server with a throwaway CA."""
import datetime
import ipaddress
import socketserver
import ssl
import tempfile
import threading
from unittest import mock

from django.test import override_settings, SimpleTestCase

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from brand_api.models import SenderAccount
from message_api.providers import Outgoing, SendError
from message_api.providers.smtp import SmtpProvider


def make_certificate(folder):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName(
            [x509.DNSName("localhost")]), critical=False)
        .add_extension(
            x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256()))
    cert_path, key_path = f"{folder}/cert.pem", f"{folder}/key.pem"
    with open(cert_path, "wb") as output:
        output.write(certificate.public_bytes(serialization.Encoding.PEM))
    with open(key_path, "wb") as output:
        output.write(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
    return cert_path, key_path


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        sock = self.request
        try:
            if self.server.implicit:
                sock = self.server.context.wrap_socket(sock, server_side=True)
            self.talk(sock)
        except (OSError, ssl.SSLError):
            pass  # the client rejected the certificate

    def talk(self, sock):
        stream = sock.makefile("rb")

        def reply(line):
            sock.sendall((line + "\r\n").encode())

        reply("220 test")
        while line := stream.readline():
            word = line.split()[0].upper()
            if word == b"EHLO":
                reply("250-test\r\n250-STARTTLS\r\n250 AUTH PLAIN")
            elif word == b"STARTTLS":
                reply("220 go")
                sock = self.server.context.wrap_socket(sock, server_side=True)
                stream = sock.makefile("rb")
            elif word == b"AUTH":
                reply("235 ok")
            elif word == b"DATA":
                reply("354 go")
                while stream.readline() not in (b".\r\n", b""):
                    pass
                self.server.received += 1
                reply("250 stored")
            elif word == b"QUIT":
                reply("221 bye")
                return
            else:
                reply("250 ok")


@override_settings(ALLOW_PRIVATE_SMTP=True, SMTP_TIMEOUT=5)
class TlsTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.cert, key = make_certificate(folder.name)
        cls.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cls.context.load_cert_chain(cls.cert, key)

    def serve(self, implicit):
        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        server.context, server.implicit = self.context, implicit
        server.received = 0
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def send(self, security, host="localhost"):
        server = self.serve(implicit=security == "ssl")
        sender = SenderAccount(channel="email", provider="smtp", config={
            "host": host, "port": server.server_address[1],
            "security": security, "username": "u",
            "from_email": "shop@example.test"})
        sender.set_credentials({"password": "p"})
        trusted = ssl.create_default_context(cafile=self.cert)
        # The certificate names `localhost`; always connect to IPv4.
        with mock.patch.object(
                ssl, "create_default_context", return_value=trusted):
            with mock.patch(
                    "message_api.providers.smtp.public_address",
                    return_value=str(ipaddress.ip_address("127.0.0.1"))):
                SmtpProvider(sender).send(Outgoing(
                    to="a@example.test", subject="s", body="<p>b</p>"))
        return server

    def test_sends_over_starttls_and_ssl(self):
        for security in ("starttls", "ssl"):
            self.assertEqual(self.send(security).received, 1, security)

    def test_a_certificate_for_another_name_is_refused(self):
        for security in ("starttls", "ssl"):
            with self.assertRaises(SendError, msg=security) as caught:
                self.send(security, host="mail.example.test")
            self.assertIn("secure connection", str(caught.exception))
