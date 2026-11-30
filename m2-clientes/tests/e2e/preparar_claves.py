# Prepara las claves del entorno E2E (docker-compose.test.yml).
#
# En el E2E real la API valida los tokens contra un JWKS, igual que en producción contra M1.
# Para no depender de Keycloak, este script genera un par RSA descartable:
#   tests/e2e/.claves/privada.pem      → con esta firma los tokens el test (nunca sale de la máquina)
#   tests/e2e/.claves/jwks/jwks.json   → la parte pública; la sirve el contenedor "m1-jwks"
# La carpeta .claves está en .gitignore y en .dockerignore (tests/), así que no se versiona
# ni entra en la imagen de la API. Se regenera en cada corrida del CI.
#
# Uso (desde m2-clientes/):  python tests/e2e/preparar_claves.py
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

CARPETA = Path(__file__).resolve().parent / ".claves"
KID = "m2-e2e"  # PyJWKClient solo usa claves con "kid"; el token lleva el mismo en su encabezado


def main():
    (CARPETA / "jwks").mkdir(parents=True, exist_ok=True)
    privada = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    (CARPETA / "privada.pem").write_bytes(
        privada.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    jwk = RSAAlgorithm.to_jwk(privada.public_key(), as_dict=True)
    jwk.update({"kid": KID, "use": "sig", "alg": "RS256"})
    (CARPETA / "jwks" / "jwks.json").write_text(json.dumps({"keys": [jwk]}), encoding="utf-8")
    print(f"Claves E2E generadas en {CARPETA}")


if __name__ == "__main__":
    main()
