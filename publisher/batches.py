"""Этапы жизни выгрузки: создана → на хостинге → ссылки проверены → принята Pinterest → хостинг очищен."""

STAGES = ["created", "uploaded", "verified", "pinterest", "cleaned"]


def host_state(db, batch, settings=None):
    """Что мы знаем о картинках на хостинге: '', 'uploaded', 'verified' или 'cleaned'.
    settings — готовый снимок db.all_settings(), чтобы не открывать базу на каждую выгрузку."""
    if settings is not None:
        return settings.get(f"host_{batch}", "") or settings.get(f"gh_{batch}", "")
    return db.get_setting(f"host_{batch}", "") or db.get_setting(f"gh_{batch}", "")


def set_host_state(db, batch, value):
    db.set_setting(f"host_{batch}", value)


def stage_of(db, row, settings=None):
    """row: строка из db.batches() (batch, cnt, ok_cnt)."""
    state = host_state(db, row["batch"], settings)
    if state == "cleaned":
        return "cleaned"
    if row["cnt"] and (row["ok_cnt"] or 0) >= row["cnt"]:
        return "pinterest"
    if state in ("uploaded", "verified"):
        return state
    return "created"


def next_action(stage, can_upload):
    """Какое действие предложить следующим."""
    if stage == "created":
        return "upload" if can_upload else "manual_check"
    return {"uploaded": "check", "verified": "confirm_pinterest",
            "pinterest": "clean", "cleaned": "done"}[stage]
