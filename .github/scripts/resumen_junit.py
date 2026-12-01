# Convierte reportes JUnit XML de pytest en una tabla Markdown para $GITHUB_STEP_SUMMARY.
# Deja en el panel de cada corrida cuántos tests pasaron/fallaron (evidencia para la bitácora del TP).
#   python .github/scripts/resumen_junit.py "Título" ruta/al/reporte.xml >> "$GITHUB_STEP_SUMMARY"
import sys
import xml.etree.ElementTree as ET  # nosec B405 - el XML lo genera pytest en el mismo job


def main(titulo: str, ruta: str):
    try:
        raiz = ET.parse(ruta).getroot()  # nosec B314
    except (OSError, ET.ParseError):
        print(f"### {titulo}\n\nNo se generó el reporte `{ruta}` (el job falló antes de correr los tests).\n")
        return
    suites = [raiz] if raiz.tag == "testsuite" else raiz.findall("testsuite")
    total = sum(int(s.get("tests", 0)) for s in suites)
    fallas = sum(int(s.get("failures", 0)) + int(s.get("errors", 0)) for s in suites)
    salteados = sum(int(s.get("skipped", 0)) for s in suites)
    segundos = sum(float(s.get("time", 0)) for s in suites)
    estado = "❌" if fallas else "✅"
    print(f"### {estado} {titulo}\n")
    print("| Total | Pasaron | Fallaron | Salteados | Duración |\n|---:|---:|---:|---:|---:|")
    print(f"| {total} | {total - fallas - salteados} | {fallas} | {salteados} | {segundos:.1f} s |\n")
    fallidos = [
        f"{c.get('classname')}::{c.get('name')}"
        for s in suites
        for c in s.iter("testcase")
        if c.find("failure") is not None or c.find("error") is not None
    ]
    if fallidos:
        print("**Fallidos:**\n")
        print("\n".join(f"- `{f}`" for f in fallidos[:30]) + "\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # emojis aunque la consola local no sea UTF-8
    main(sys.argv[1], sys.argv[2])
