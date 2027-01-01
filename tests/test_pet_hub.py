# -*- coding: utf-8 -*-
import json

from integrations.pet_hub import PetHub

def test_pet_hub_returns_whitelisted_state_without_user_or_secret_data(tmp_path):
    assets = tmp_path / "assets" / "model"
    assets.mkdir(parents=True)
    (assets / "manifest.json").write_text(json.dumps({
        "model": "demo-model",
        "displayName": "演示鲸鱼",
        "source": "测试模型",
        "motions": {
            "idle": {"label": "待机", "loop": True},
            "nod": {"label": "点头", "loop": False},
        },
        "expressions": {"开心": {}, "问号": {}},
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "data.json").write_text(json.dumps({
        "skin": "sakura",
        "theme": "樱花",
        "uiTheme": "dark",
        "wear": {"eye": "圆眼镜", "head": ["头箍", "蝴蝶结贴纸"]},
        "mood": {"joy": 50, "arousal": -10, "intimacy": 20, "trust": 65},
        "aff": {"v": 45, "day": "2026-12-28"},
        "zoom": 1.25,
        "companion": {"mode": "active", "qStart": "23:00", "qEnd": "07:00"},
        "chatCfg": {"key": "SECRET_MODEL_KEY", "model": "test-model"},
        "chat": [{"text": "绝密聊天正文"}],
        "persona": {"nick": "私有昵称"},
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "state.json").write_text(json.dumps({
        "x": 100, "y": 200, "wcss": 360, "hcss": 520,
        "pin": True, "collapsed": False,
    }), encoding="utf-8")

    hub = PetHub(tmp_path, "secret", assets)
    auth = {"X-Study-Token": "secret"}
    assert hub.handle("GET", "/api/pet/status")[0] == 401

    status, _, body = hub.handle("GET", "/api/pet/status", headers=auth)
    raw = body.decode("utf-8")
    data = json.loads(raw)
    assert status == 200 and data["ok"] is True and data["readOnly"] is True
    assert data["character"]["name"] == "糯米"
    assert data["character"]["modelName"] == "演示鲸鱼"
    assert data["appearance"]["theme"] == "樱花"
    assert data["appearance"]["wear"][1]["value"] == "头箍、蝴蝶结贴纸"
    assert data["state"]["mood"]["joy"] == 50
    assert data["state"]["mood"]["label"] == "开心"
    assert data["state"]["mood"]["stage"] == "亲近·信你"
    assert data["state"]["affinity"]["value"] == 45
    assert data["state"]["affinity"]["level"] == "亲近"
    assert data["settings"]["zoom"] == 1.25
    assert data["settings"]["companion"]["mode"] == "active"
    assert [action["name"] for action in data["actions"]] == ["待机", "点头"]
    assert data["expressionCount"] == 2
    assert data["window"]["pin"] is True and data["window"]["width"] == 360
    assert "SECRET_MODEL_KEY" not in raw
    assert "绝密聊天正文" not in raw and "私有昵称" not in raw

    assert hub.handle("POST", "/api/pet/status", headers=auth)[0] == 405
    assert hub.handle("GET", "/api/pet/nope", headers=auth)[0] == 404


def test_pet_hub_works_with_empty_app_dir(tmp_path):
    hub = PetHub(tmp_path, "secret")
    status, _, body = hub.handle(
        "GET", "/api/pet/health", headers={"X-Study-Token": "secret"})
    assert status == 200 and json.loads(body)["service"] == "whalepet-pet"
    status, _, body = hub.handle(
        "GET", "/api/pet/status", headers={"X-Study-Token": "secret"})
    data = json.loads(body)
    assert status == 200 and data["character"]["name"] == "糯米"
    assert data["state"]["affinity"]["value"] == 0


def test_pet_hub_usage_endpoint_returns_summary(tmp_path):
    import datetime

    hub = PetHub(tmp_path, "secret")
    auth = {"X-Study-Token": "secret"}

    status, _, body = hub.handle("GET", "/api/pet/usage", headers=auth)
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    assert data["total"] == 0 and data["cost"] == 0 and data["calls"] == 0
    assert data["days"] == []

    today = datetime.date.today().isoformat()
    (tmp_path / "usage.json").write_text(json.dumps({
        "days": {
            today: {"prompt": 100, "completion": 50, "total": 150,
                    "cached": 20, "calls": 3, "cost": 0.0123, "priceKnown": True}
        }
    }, ensure_ascii=False), encoding="utf-8")

    status, _, body = hub.handle("GET", "/api/pet/usage", headers=auth)
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    assert data["total"] == 150 and data["calls"] == 3
    assert round(data["cost"], 4) == 0.0123
    assert data["week"]["total"] == 150
    assert data["days"][0]["date"] == today

    assert hub.handle("POST", "/api/pet/usage", headers=auth)[0] == 405
    assert hub.handle("GET", "/api/pet/usage")[0] == 401


def test_pet_hub_wardrobe_read_and_write(tmp_path):
    hub = PetHub(tmp_path, "secret")
    auth = {"X-Study-Token": "secret"}

    status, _, body = hub.handle("GET", "/api/pet/wardrobe", headers=auth)
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    assert data["wear"] == {"eye": "", "head": [], "hand": "", "scene": "", "extra": ""}
    assert data["theme"] == "" and data["uiTheme"] == "light"
    assert data["autoDress"] is True and data["autoDressDate"] == ""

    (tmp_path / "data.json").write_text(json.dumps({
        "chatCfg": {"key": "KEEP"},
        "wear": {"eye": "圆眼镜", "head": ["兔兔贴纸"], "hand": "", "scene": ""},
        "theme": "樱花",
        "uiTheme": "light",
    }, ensure_ascii=False), encoding="utf-8")

    status, _, body = hub.handle("GET", "/api/pet/wardrobe", headers=auth)
    data = json.loads(body)
    assert data["wear"]["eye"] == "圆眼镜"
    assert data["wear"]["head"] == ["兔兔贴纸"]
    assert data["theme"] == "樱花"

    payload = json.dumps({
        "wear": {"eye": "墨镜", "head": ["猫猫贴纸", "头箍", "多余"], "hand": "画笔"},
        "theme": "夜空",
        "uiTheme": "dark",
        "autoDress": False,
        "autoDressDate": "2027-01-01",
    }).encode("utf-8")
    status, _, body = hub.handle("POST", "/api/pet/wardrobe", body=payload, headers=auth)
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    assert data["wear"]["eye"] == "墨镜"
    assert data["wear"]["head"] == ["猫猫贴纸", "头箍"]
    assert data["wear"]["hand"] == "画笔" and data["wear"]["scene"] == ""
    assert data["theme"] == "夜空" and data["uiTheme"] == "dark"
    assert data["autoDress"] is False and data["autoDressDate"] == "2027-01-01"

    payload = json.dumps({"autoDress": True}).encode("utf-8")
    status, _, body = hub.handle("POST", "/api/pet/wardrobe", body=payload, headers=auth)
    data = json.loads(body)
    assert data["autoDress"] is True and data["autoDressDate"] == "2027-01-01"

    saved = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    assert saved["chatCfg"] == {"key": "KEEP"}
    assert saved["theme"] == "夜空"
    assert (tmp_path / "data.json.prev").exists()

    assert hub.handle("GET", "/api/pet/wardrobe")[0] == 401
    assert hub.handle("POST", "/api/pet/wardrobe", body=b"notjson", headers=auth)[0] == 400
    assert hub.handle("PUT", "/api/pet/wardrobe", headers=auth)[0] == 405
