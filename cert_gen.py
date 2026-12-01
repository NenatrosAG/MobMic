"""
cert_gen.py - Automatic Self-Signed SSL Certificate Generator for MobMic
Ensures mobile browsers (Safari/Chrome) can use navigator.mediaDevices.getUserMedia
over the local Wi-Fi / LAN network.
"""

import os
import socket
import ipaddress
import datetime
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

CERTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs")
CERT_FILE = os.path.join(CERTS_DIR, "server.crt")
KEY_FILE = os.path.join(CERTS_DIR, "server.key")


def get_local_ip() -> str:
    """Detect the active local LAN / Wi-Fi IP address."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Does not actually send data; used to determine outgoing interface
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def _cert_matches_ip(cert_path: str, ip_str: str) -> bool:
    """Verify existing certificate is not expired and covers the active LAN IP."""
    try:
        with open(cert_path, "rb") as f:
            cert = x509.load_pem_x509_certificate(f.read())

        now = datetime.datetime.now(datetime.timezone.utc)
        if cert.not_valid_after_utc <= now + datetime.timedelta(days=7):
            return False

        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        try:
            target_ip = ipaddress.ip_address(ip_str)
            return target_ip in san.get_values_for_type(x509.IPAddress)
        except ValueError:
            return ip_str in san.get_values_for_type(x509.DNSName)
    except Exception:
        return False


def generate_certificates(force: bool = False, custom_ip: str = None) -> tuple[str, str]:
    """
    Generate self-signed SSL cert and private key if missing, expiring, or IP changed.
    Returns (cert_path, key_path).
    """
    os.makedirs(CERTS_DIR, exist_ok=True)
    ip_str = custom_ip or get_local_ip()

    if (
        not force
        and os.path.exists(CERT_FILE)
        and os.path.exists(KEY_FILE)
        and _cert_matches_ip(CERT_FILE, ip_str)
    ):
        return CERT_FILE, KEY_FILE

    # Generate RSA Private Key
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    # Subject and Issuer
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "Local"),
        x509.NameAttribute(NameOID.LOCALITY_NAME, "Local"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "MobMic"),
        x509.NameAttribute(NameOID.COMMON_NAME, ip_str),
    ])

    # Subject Alternative Names (SAN)
    san_list = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    try:
        parsed_ip = ipaddress.ip_address(ip_str)
        san_list.append(x509.IPAddress(parsed_ip))
    except ValueError:
        san_list.append(x509.DNSName(ip_str))

    # Certificate Builder
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(
            x509.SubjectAlternativeName(san_list),
            critical=False,
        )
        .sign(private_key, hashes.SHA256())
    )

    # Write Private Key
    with open(KEY_FILE, "wb") as f:
        f.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )

    # Write Certificate
    with open(CERT_FILE, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))

    print(f"[CertGen] Created SSL certificate for {ip_str} in {CERTS_DIR}")
    return CERT_FILE, KEY_FILE


if __name__ == "__main__":
    cert, key = generate_certificates()
    print("Cert:", cert)
    print("Key:", key)
