"""Typer CLI: xunji / xj."""

from __future__ import annotations

from typing import Optional

import typer

from xunji import help_text as ht
from xunji import i18n
from xunji.commands.body import body_app
from xunji.commands.train import train_app
from xunji.config import config_file, fingerprint, peek, set_key
from xunji.constants import EXIT_OK, EXIT_USAGE
from xunji.errors import XunjiError
from xunji.present import emit_error, emit_json, emit_lines

app = typer.Typer(
    rich_markup_mode=None,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
    help=ht.ROOT_HELP,
    epilog=ht.EPILOG,
)


def _finish(err: XunjiError, json_errors: bool) -> None:
    emit_error(err, json_errors=json_errors)
    raise typer.Exit(code=err.code)


@app.callback()
def main_callback(
    ctx: typer.Context,
    lang: str = typer.Option("both", "--lang", help=ht.OPT_LANG),
    timeout: float = typer.Option(30, "--timeout", help=ht.OPT_TIMEOUT),
    quiet: bool = typer.Option(False, "--quiet", "-q", help=ht.OPT_QUIET),
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    if lang not in ("both", "en", "zh"):
        typer.echo("--lang 只能是 both、en 或 zh", err=True)
        raise typer.Exit(code=EXIT_USAGE)
    i18n.LANG = lang
    ctx.ensure_object(dict)
    ctx.obj["timeout"] = timeout
    ctx.obj["quiet"] = quiet
    ctx.obj["json_output"] = json_output
    ctx.obj["json_errors"] = json_errors


@app.command("setup", help=ht.CMD_SETUP)
def setup(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    text = "\n".join(
        [
            "请到训记 App 分别申请训练数据密钥和身体数据密钥。",
            "然后执行：",
            "  xunji config set train --api-key <训练密钥>",
            "  xunji config set body --api-key <身体密钥>",
            "本命令不访问网络。",
            f"配置文件：{config_file()}",
        ]
    )
    use_json = json_output or bool((ctx.find_root().obj or {}).get("json_output"))
    if use_json:
        emit_json({"status": None, "headers": {}, "body": {"text": text}, "saved_to": None})
    else:
        emit_lines(text.splitlines())
    del json_errors


config_app = typer.Typer(
    help=ht.CMD_CONFIG,
    no_args_is_help=True,
    rich_markup_mode=None,
    context_settings={"help_option_names": ["-h", "--help"]},
)
app.add_typer(config_app, name="config")
app.add_typer(train_app, name="train")
app.add_typer(body_app, name="body")


@config_app.command("set", help=ht.CMD_CONFIG_SET)
def config_set(
    ctx: typer.Context,
    domain: str = typer.Argument(..., help="train 或 body"),
    api_key: Optional[str] = typer.Option(None, "--api-key", help=ht.OPT_API_KEY),
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    je = json_errors or bool((ctx.find_root().obj or {}).get("json_errors"))
    jo = json_output or bool((ctx.find_root().obj or {}).get("json_output"))
    try:
        if api_key is None:
            raise XunjiError(EXIT_USAGE, "usage", "请用 --api-key 传入密钥")
        set_key(domain, api_key)
    except XunjiError as err:
        _finish(err, je)
    label = "训练" if domain == "train" else "身体"
    if jo:
        emit_json(
            {
                "status": None,
                "headers": {},
                "body": {"domain": domain, "saved": True},
                "saved_to": str(config_file()),
            }
        )
    else:
        emit_lines([f"已保存{label}密钥。", f"配置文件：{config_file()}"])


@config_app.command("show", help=ht.CMD_CONFIG_SHOW)
def config_show(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    je = json_errors or bool((ctx.find_root().obj or {}).get("json_errors"))
    jo = json_output or bool((ctx.find_root().obj or {}).get("json_output"))
    try:
        rows = []
        body: dict[str, dict] = {}
        for domain, label in (("train", "训练"), ("body", "身体")):
            key = peek(domain)
            if key:
                digest = fingerprint(key)
                rows.append(f"{domain}  已配置  指纹 {digest}")
                body[domain] = {"configured": True, "fingerprint": digest, "label": label}
            else:
                rows.append(f"{domain}  未配置")
                body[domain] = {"configured": False, "fingerprint": None, "label": label}
    except XunjiError as err:
        _finish(err, je)
    if jo:
        emit_json({"status": None, "headers": {}, "body": body, "saved_to": str(config_file())})
    else:
        emit_lines(rows)


@config_app.command("path", help=ht.CMD_CONFIG_PATH)
def config_path(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
) -> None:
    path = str(config_file())
    jo = json_output or bool((ctx.find_root().obj or {}).get("json_output"))
    if jo:
        emit_json({"status": None, "headers": {}, "body": {"path": path}, "saved_to": path})
    else:
        emit_lines([path])
    raise typer.Exit(code=EXIT_OK)
