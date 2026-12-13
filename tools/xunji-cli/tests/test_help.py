"""Source, help, and skill text stay inside the phase-1 read API."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]

PATH_NEEDLES = (
    "api_upsert_trains_for_llm_v2",
    "/open/body/upsert_gzip",
    "/open/food",
    "/open/plan",
    "agent_personal_templates",
    "xjllm_",
    "xjbody_",
    "upsert",
)
FLAG_NEEDLES = ("dry_run", "--confirm")


def _files(folder: Path) -> list[Path]:
    if folder.is_file():
        return [folder]
    return [path for path in folder.rglob("*") if path.is_file() and path.suffix in {".py", ".md", ".toml"}]


def test_phase1_sources_have_no_write_api_or_real_key_prefix():
    packaged = _files(ROOT / "src") + _files(ROOT / "README.md") + _files(ROOT / "README.zh.md")
    skill = _files(REPO / "skills" / "xunji-cli")
    for path in packaged:
        text = path.read_text(encoding="utf-8")
        for needle in PATH_NEEDLES + FLAG_NEEDLES:
            assert needle not in text, f"{needle} in {path}"
    for path in skill:
        text = path.read_text(encoding="utf-8")
        for needle in PATH_NEEDLES:
            assert needle not in text, f"{needle} in {path}"
