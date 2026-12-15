#!/usr/bin/env python3
"""Genera un informe corto de la CI (Markdown + diagramas Mermaid).

Entradas (todas opcionales):
  JOB_API, JOB_WEB, JOB_DEPS, JOB_E2E, JOB_PERF  resultado de cada job (success/failure/skipped/cancelled)
  audit-frontend.json, audit-admin.json   salida de `npm audit --json`
  pip-audit.json                          salida de `pip-audit -f json`
Salida: informe-ci.md y, si existe, el resumen de la ejecución ($GITHUB_STEP_SUMMARY).
"""
import json
import os
import sys

SEV = ["critical", "high", "moderate", "low"]
SEV_ES = {"critical": "Crítica", "high": "Alta", "moderate": "Media", "low": "Baja"}
JOBS = [("api", "JOB_API", "Backend<br/>pytest"), ("web", "JOB_WEB", "Frontend y admin<br/>lint, tests, build"),
        ("deps", "JOB_DEPS", "Dependencias<br/>pip-audit, npm audit"), ("e2e", "JOB_E2E", "Funcionales<br/>Selenium"),
        ("perf", "JOB_PERF", "Rendimiento<br/>estrés y anti-DDoS")]
HELP = {
    "api": "Abre el job **API (pytest)**, localiza el test en rojo y reprodúcelo con `pytest -q --ignore=tests/selenium`.",
    "web": "Abre el job del frontend o admin que falla; reprodúcelo con `npm run lint`, `npm test` y `npm run build`.",
    "deps": "Aplica los arreglos de la tabla de vulnerabilidades (más abajo).",
    "e2e": "Descarga el artefacto `informe-e2e` (`api.log`, `web.log`, resultados) y mira qué test de Selenium falla.",
    "perf": "Descarga el artefacto `informe-rendimiento` (`resultados_estres.json`, `resultados_ddos.json`) y revisa errores o p95 fuera de umbral.",
}
ICON = {"success": "✅", "failure": "❌", "skipped": "⏭️", "cancelled": "⚪"}
CLASS = {"success": "ok", "failure": "fail"}


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def npm_findings(proj):
    data = load(f"audit-{proj}.json")
    if not data or "vulnerabilities" not in data:
        return None, []
    rows = []
    for name, v in data["vulnerabilities"].items():
        fix = v.get("fixAvailable")
        if fix is True:
            how = f"`npm audit fix` en `{proj}`"
        elif isinstance(fix, dict):
            how = (f"actualizar a `{fix['name']}@{fix['version']}`" +
                   (" (cambio mayor: probar)" if fix.get("isSemVerMajor") else "") + f" en `{proj}`")
        else:
            how = "sin arreglo automático: revisar a mano"
        rows.append((v.get("severity", "low"), name, proj, how))
    return data.get("metadata", {}).get("vulnerabilities", {}), rows


def pip_findings():
    data = load("pip-audit.json")
    if data is None:
        return None, []
    deps = data.get("dependencies", data) if isinstance(data, dict) else data
    rows = []
    for d in deps:
        vulns = d.get("vulns", [])
        if not vulns:
            continue
        fixes = [fv for v in vulns for fv in (v.get("fix_versions") or [])]
        best = max(fixes, key=lambda x: [int(t) if t.isdigit() else 0 for t in x.split(".")], default="")
        how = f"`pip install -U {d['name']}=={best}`" if best else "sin versión corregida: revisar a mano"
        rows.append(("high", f"{d['name']} {d['version']} ({len(vulns)} avisos)", "backend", how))
    return {"total": len(rows)}, rows


def main():
    status = {k: os.environ.get(env, "skipped") for k, env, _ in JOBS}
    counts = {s: 0 for s in SEV}
    rows, checked = [], []
    for proj in ("frontend", "admin"):
        meta, r = npm_findings(proj)
        if meta is not None:
            checked.append(proj)
            for s in SEV:
                counts[s] += int(meta.get(s, 0))
            rows += r
    meta, r = pip_findings()
    if meta is not None:
        checked.append("backend")
        counts["high"] += sum(int(x[1].split("(")[1].split()[0]) for x in r)
        rows += r
    total = sum(counts.values())

    out = ["# Informe de la CI", ""]
    ok = sum(1 for s in status.values() if s == "success")
    out.append(f"**Resultado: {ok} de {len(JOBS)} jobs en verde.**" + ("" if ok == len(JOBS) else " Hay cosas por arreglar."))
    out += ["", "## Pipeline", "", "```mermaid", "flowchart LR"]
    for k, _, label in JOBS:
        out.append(f'  {k}["{ICON.get(status[k], "⚪")} {label}"]:::{CLASS.get(status[k], "other")}')
    out += ["  api --> e2e", "  web --> e2e", "  api --> perf", "  web --> perf",
            "  classDef ok fill:#d4edda,stroke:#2e7d32,color:#111",
            "  classDef fail fill:#f8d7da,stroke:#c62828,color:#111",
            "  classDef other fill:#eee,stroke:#888,color:#111", "```", "", "## Dependencias", ""]
    if not checked:
        out.append("No hay datos del análisis de dependencias en esta ejecución.")
    elif total == 0:
        out.append(f"✅ Sin vulnerabilidades en: {', '.join(checked)}.")
    else:
        out += ["```mermaid", "pie showData title Vulnerabilidades por gravedad"]
        out += [f'  "{SEV_ES[s]}" : {counts[s]}' for s in SEV if counts[s]]
        out += ["```", "", "Las más graves (agrupadas por paquete):", "",
                "| Gravedad | Paquete | Dónde | Cómo arreglarlo |", "|---|---|---|---|"]
        grouped = {}
        for sev, name, where, how in rows:
            g = grouped.setdefault(name, [sev, set(), how])
            g[1].add(where)
            if sev in SEV and SEV.index(sev) < SEV.index(g[0]):
                g[0] = sev
        serious = sorted(((v[0], n, ", ".join(sorted(v[1])), v[2]) for n, v in grouped.items()
                          if v[0] in ("critical", "high")), key=lambda x: SEV.index(x[0]))
        for sev, name, where, how in serious[:8]:
            out.append(f"| {SEV_ES[sev]} | {name} | {where} | {how.split(' en `')[0]} |")
        rest = len(grouped) - min(len(serious), 8)
        if rest > 0:
            out.append(f"\n…y {rest} paquetes más de gravedad media o baja (se arreglan con el mismo comando).")

    todo = [HELP[k] for k, _, _ in JOBS if status[k] == "failure" and k != "deps"]
    if any(x[2] == "backend" for x in rows):
        todo.append("En el backend: actualiza el paquete indicado en `requirements.txt` y ejecuta `pytest`.")
    if any(x[2] != "backend" for x in rows):
        todo.append("En `frontend` y `admin`: `npm audit fix`, y después `npm test`, `npm run lint` y `npm run build`.")
    if total:
        todo.append("Sube el cambio (`git add`, `commit`, `push`) y comprueba que la CI vuelve a verde.")
    out += ["", "## Pasos para solucionarlo", ""]
    out += [f"{i}. {t}" for i, t in enumerate(todo, 1)] if todo else ["Nada que hacer: todo en orden. 🎉"]
    text = "\n".join(out) + "\n"

    with open("informe-ci.md", "w", encoding="utf-8") as f:
        f.write(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    sys.exit(main())
