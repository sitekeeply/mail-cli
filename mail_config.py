"""Local account selection, legacy env support and private JSON storage."""

import json
import os
import re
import tempfile
from contextlib import contextmanager
from email.errors import HeaderParseError
from email.headerregistry import Address
from pathlib import Path

VERSION = Path(__file__).with_name("VERSION").read_text(encoding="ascii").strip()
PROTOCOL_FIELDS = {
    "imap": ("MAIL_IMAP_HOST", "MAIL_IMAP_PORT"),
    "smtp": ("MAIL_SMTP_HOST", "MAIL_SMTP_PORT", "MAIL_SMTP_MODE"),
}
SERVER_FIELDS = (*PROTOCOL_FIELDS["imap"], *PROTOCOL_FIELDS["smtp"])
LEGACY_KEYS = {"MAIL_USER", "MAIL_PASS", *SERVER_FIELDS}
ACCOUNTS = "accounts.json"


def config_dir():
    return Path(os.environ.get("MAIL_CLI_CONFIG_DIR") or "~/.config/mail-cli").expanduser()


def check_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w][\w.-]{0,63}", name):
        raise ValueError("use a 1-64 character name starting with a letter, digit or _ (also allows . and -)")
    return name


def read_store(filename):
    path = config_dir() / filename
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise ValueError(f"invalid JSON in {path}") from exc
    if not isinstance(data, dict):
        raise TypeError(f"expected an object in {path}")
    return data


@contextmanager
def edit_store(filename):
    """Serialize CLI/MCP edits and replace the file only after a complete write."""
    root = config_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root / ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_store(filename)
        yield data
        fd, temp = tempfile.mkstemp(dir=root, prefix=f".{filename}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, root / filename)
        finally:
            Path(temp).unlink(missing_ok=True)


def _legacy():
    paths = [config_dir() / "env"]
    if not os.environ.get("MAIL_CLI_CONFIG_DIR") and os.name != "nt":
        paths.append(Path("/etc/mail-cli.env"))
    cfg = {}
    for path in paths:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = (part.strip() for part in line.split("=", 1))
            if key in LEGACY_KEYS:
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                    value = value[1:-1]
                if value:
                    cfg[key] = value
        break
    cfg.update({k: os.environ[k] for k in LEGACY_KEYS if os.environ.get(k)})
    return cfg


def _accounts(data):
    profiles = data.get("accounts", {})
    if (
        not isinstance(profiles, dict)
        or "legacy" in profiles
        or not all(isinstance(v, dict) for v in profiles.values())
    ):
        raise ValueError("invalid accounts.json: expected named accounts")
    result = dict(profiles)
    legacy = _legacy()
    if legacy.get("MAIL_USER") and not legacy.get("MAIL_PASS", "").startswith("REPLACE_WITH"):
        result["legacy"] = legacy
    return result


def _default(data, profiles):
    if "default" in data:
        return data["default"]
    return "legacy" if "legacy" in profiles else None


def _validated(cfg):
    cfg = dict(cfg)
    if "MAIL_PASS_ENV" in cfg and (
        not isinstance(cfg["MAIL_PASS_ENV"], str)
        or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", cfg["MAIL_PASS_ENV"])
    ):
        raise ValueError("invalid password environment variable name")
    user = cfg.get("MAIL_USER")
    try:
        if not isinstance(user, str) or not Address(addr_spec=user).domain:
            raise ValueError
    except (TypeError, ValueError, IndexError, HeaderParseError) as exc:
        raise ValueError("MAIL_USER must be a single email address") from exc
    for key in ("MAIL_IMAP_HOST", "MAIL_SMTP_HOST"):
        if key in cfg and (not isinstance(cfg[key], str) or not re.fullmatch(r"[^\s/\x00]+", cfg[key])):
            raise ValueError(f"invalid {key}")
    for key in ("MAIL_IMAP_PORT", "MAIL_SMTP_PORT"):
        if key not in cfg:
            continue
        if not re.fullmatch(r"[0-9]{1,5}", str(cfg[key])) or not 1 <= int(cfg[key]) <= 65535:
            raise ValueError(f"{key} must be a port from 1 to 65535")
        cfg[key] = int(cfg[key])
    if "MAIL_SMTP_MODE" in cfg:
        mode = str(cfg["MAIL_SMTP_MODE"]).lower()
        if mode not in ("ssl", "starttls"):
            raise ValueError("MAIL_SMTP_MODE must be ssl or starttls")
        cfg["MAIL_SMTP_MODE"] = mode
    return cfg


def _info(name, cfg, default):
    # Only allow known public fields out of the credential store.
    public = {
        "name": name,
        "default": name == default,
        "user": cfg["MAIL_USER"],
        "password_source": "environment" if "MAIL_PASS_ENV" in cfg else "stored",
    }
    if name == "legacy":
        public["password_source"] = "legacy"
    for key in SERVER_FIELDS:
        if key in cfg:
            public[key.removeprefix("MAIL_").lower()] = cfg[key]
    return public


def list_accounts():
    data = read_store(ACCOUNTS)
    profiles = _accounts(data)
    default = _default(data, profiles)
    return [_info(n, _validated(profiles[n]), default) for n in sorted(profiles)]


def _select(data, name):
    profiles = _accounts(data)
    default = _default(data, profiles)
    if name is None:
        name = os.environ.get("MAIL_ACCOUNT") or default
    if name is None:
        raise ValueError(
            "no default account: run 'mail-cli account add NAME --user EMAIL' "
            "or 'mail-cli account use NAME', or configure MAIL_USER and MAIL_PASS"
        )
    if check_name(name) not in profiles:
        raise ValueError(f"unknown account: {name}")
    return name, _validated(profiles[name]), default


def show_account(name=None):
    return _info(*_select(read_store(ACCOUNTS), name))


def _check_password(password, name):
    if not isinstance(password, str) or not password or password.startswith("REPLACE_WITH"):
        raise ValueError(f"missing IMAP/SMTP password for account {name}")
    if any(c in password for c in "\x00\r\n"):
        raise ValueError("invalid IMAP/SMTP password: expected one line")


def load_config(account=None, *, protocol=None, require_password=True):
    name, cfg, _ = _select(read_store(ACCOUNTS), account)
    cfg["name"] = name
    if protocol:
        missing = [key for key in PROTOCOL_FIELDS[protocol] if key not in cfg]
        if missing:
            if name == "legacy":
                hint = "set " + ", ".join(missing) + " in the env file or environment"
            else:
                flags = ["--" + key[5:].lower().replace("_", "-") for key in missing]
                hint = f"run 'mail-cli account update {name}' with " + ", ".join(flags)
            raise ValueError(f"{protocol.upper()} settings missing for {name}: {hint}")
    if not require_password:
        cfg.pop("MAIL_PASS", None)
        return cfg
    if "MAIL_PASS_ENV" in cfg:
        cfg["MAIL_PASS"] = os.environ.get(cfg["MAIL_PASS_ENV"])
    _check_password(cfg.get("MAIL_PASS"), name)
    return cfg


def save_account(name, *, update=False, default=False, **options):
    if check_name(name) == "legacy":
        raise ValueError("legacy is reserved for MAIL_* and the env file")
    with edit_store(ACCOUNTS) as data:
        profiles = _accounts(data)
        if update and name not in profiles:
            raise ValueError(f"unknown account: {name}")
        if not update and name in profiles:
            raise ValueError(f"account already exists: {name} (use 'account update')")
        cfg = dict(profiles.get(name, {}))
        if "password" in options and "password_env" in options:
            raise ValueError("choose a single password source")
        if "password" in options:
            cfg.pop("MAIL_PASS_ENV", None)
            cfg["MAIL_PASS"] = options.pop("password")
        if "password_env" in options:
            cfg.pop("MAIL_PASS", None)
            cfg["MAIL_PASS_ENV"] = options.pop("password_env")
        if "MAIL_PASS_ENV" not in cfg:
            _check_password(cfg.get("MAIL_PASS"), name)
        for key, value in options.items():
            field = "MAIL_" + key.upper()
            if field not in SERVER_FIELDS and field != "MAIL_USER":
                raise ValueError(f"unsupported account setting: {key}")
            cfg[field] = value
        cfg = _validated(cfg)
        data.setdefault("accounts", {})[name] = cfg
        if default or not profiles:
            data["default"] = name
        elif "default" not in data:
            data["default"] = _default(data, profiles)
        return _info(name, cfg, data["default"])


def use_account(name):
    with edit_store(ACCOUNTS) as data:
        name, cfg, _ = _select(data, check_name(name))
        data["default"] = name
        return _info(name, cfg, name)


def remove_account(name):
    if check_name(name) == "legacy":
        raise ValueError("remove legacy via the env file or MAIL_* environment variables")
    with edit_store(ACCOUNTS) as data:
        if name not in _accounts(data):
            raise ValueError(f"unknown account: {name}")
        del data["accounts"][name]
        if data.get("default") == name:
            # Never silently switch senders after a deletion.
            data["default"] = None
    return {"removed": name}
