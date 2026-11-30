"""Лицензионный ключ Pro (Polar): активация, проверка, освобождение компьютера.

В магазин уходят только ключ, id организации и случайный id компьютера (machine-id).
Конечные точки Polar для покупателя — без токена, нужен только id организации.
"""
import json
import os
import threading
import time
import uuid
from pathlib import Path

import requests

# заполняются, когда Alex заведёт организацию и товар в Polar; пока пусто — «Pro ещё не продаётся»
ORG_ID = ""
BENEFIT_ID = ""
BUY_URL = ""

API = "https://api.polar.sh/v1/customer-portal/license-keys"
TIMEOUT = 15


# файл license.json читают и пишут разные потоки (маршруты, проверка при запуске); сеть под замком не держим
_LOCK = threading.Lock()


class LicenseError(Exception):
    pass


def _write(path, obj):
    # атомарно: временный файл + замена
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), "utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _load(data_dir):
    try:
        d = json.loads((Path(data_dir) / "license.json").read_text("utf-8"))
        return d if isinstance(d, dict) and d.get("key") else None
    except (OSError, ValueError):
        return None


def stored_key(data_dir):
    """Сохранённый ключ или None (для app.py: приватный _load наружу не торчит)."""
    d = _load(data_dir)
    return d["key"] if d else None


def _tail(key):
    return "…" + key[-4:]


def machine_id(data_dir):
    """Случайный id компьютера: создаётся один раз, имени компьютера и почты в нём нет."""
    p = Path(data_dir) / "machine-id"
    try:
        v = p.read_text("utf-8").strip()
        if v:
            return v
    except OSError:
        pass
    # файл пропал или повреждён -> новый id; для Polar это новый компьютер и занятое место из лимита активаций
    v = str(uuid.uuid4())
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    tmp.write_text(v, "utf-8")
    os.replace(tmp, p)
    return v


def _call(post, action, body):
    try:
        return post(f"{API}/{action}", json=body, timeout=TIMEOUT)
    except (requests.ConnectionError, requests.Timeout):
        raise LicenseError("No connection to the license server. Check your internet and try again.")
    except requests.RequestException:
        raise LicenseError("Could not reach the license server. Try again later.")


def _need_shop():
    if not ORG_ID or not BENEFIT_ID:
        raise LicenseError("Pro is not on sale yet.")


def activate(key, data_dir, post):
    _need_shop()
    key = (key or "").strip()
    if not key:
        raise LicenseError("Enter your license key.")
    r = _call(post, "activate", {"key": key, "organization_id": ORG_ID, "label": machine_id(data_dir)})
    if r.status_code == 404:
        raise LicenseError("This key is not valid. Check it and try again.")
    if r.status_code == 403:
        raise LicenseError("This key is already activated on 2 computers. Release one first.")
    if r.status_code != 200:
        raise LicenseError(f"The license server refused the key (error {r.status_code}).")
    try:
        data = r.json()
        lk = data["license_key"]
        act_id, benefit, st = data["id"], lk["benefit_id"], lk.get("status", "granted")
    except (ValueError, KeyError, TypeError):
        raise LicenseError("The license server sent an unexpected answer.")
    if benefit != BENEFIT_ID:
        raise LicenseError("This key is for another product.")
    if st != "granted":
        raise LicenseError("This key is no longer active.")
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    with _LOCK:
        _write(Path(data_dir) / "license.json", {
            "key": key, "activationId": act_id, "benefitId": benefit,
            "status": "granted", "checkedAt": int(time.time())})
    return {"keyTail": _tail(key)}


def validate(data_dir, post):
    """'valid' | 'revoked' | 'offline' | 'none'. Без сети сохранённый статус не меняется."""
    d = _load(data_dir)
    if not d:
        return "none"
    if not ORG_ID or not BENEFIT_ID:
        # релиз без полных констант не должен отзывать чужие ключи
        return "offline"
    try:
        r = _call(post, "validate", {"key": d["key"], "organization_id": ORG_ID,
                                     "activation_id": d.get("activationId"),
                                     "benefit_id": BENEFIT_ID})
    except LicenseError:
        return "offline"
    if r.status_code == 404:
        # Polar больше не знает ключ или активацию (возврат денег, удаление). Это не навсегда:
        # status() даст licensed=False, а человек может ввести ключ заново, и он активируется снова
        st = "revoked"
    elif r.status_code == 200:
        try:
            j = r.json()
            # ключ от другого товара (не «Pro 2») не открывает Pro
            ok = j.get("status") == "granted" and j.get("benefit_id") == BENEFIT_ID
            st = "granted" if ok else "revoked"
        except (ValueError, AttributeError):
            return "offline"
    else:
        return "offline"
    with _LOCK:
        # пока ждали магазин, могли активировать заново (другой activationId) — новое не затираем
        cur = _load(data_dir)
        if not cur or cur.get("activationId") != d.get("activationId"):
            return "valid" if st == "granted" else "revoked"
        cur["status"] = st
        cur["checkedAt"] = int(time.time())
        _write(Path(data_dir) / "license.json", cur)
    return "valid" if st == "granted" else "revoked"


def deactivate(data_dir, post):
    """Освободить этот компьютер в Polar и забыть ключ. Без сети файл не трогаем."""
    d = _load(data_dir)
    if not d:
        return
    _need_shop()
    r = _call(post, "deactivate", {"key": d["key"], "organization_id": ORG_ID,
                                   "activation_id": d.get("activationId")})
    # 404 — активации уже нет в магазине: освобождать нечего
    if r.status_code not in (200, 204, 404):
        raise LicenseError(f"The license server refused to release this computer (error {r.status_code}).")
    with _LOCK:
        cur = _load(data_dir)
        # если за время запроса ключ активировали заново, новую активацию не стираем
        if cur and cur.get("activationId") == d.get("activationId"):
            (Path(data_dir) / "license.json").unlink(missing_ok=True)


def status(data_dir):
    d = _load(data_dir)
    if not d:
        return {"licensed": False, "revoked": False, "keyTail": None}
    ok = d.get("status") == "granted"
    return {"licensed": ok, "revoked": not ok, "keyTail": _tail(d["key"])}
