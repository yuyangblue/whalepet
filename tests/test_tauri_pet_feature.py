# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEATURE = ROOT / "tauri" / "src" / "features" / "pet"


def test_pet_feature_is_read_only_and_layered():
    api = (FEATURE / "api.ts").read_text(encoding="utf-8")
    types = (FEATURE / "types.ts").read_text(encoding="utf-8")
    view = (FEATURE / "PetView.vue").read_text(encoding="utf-8")

    assert "getJson" in api and "/api/pet/status" in api
    assert "fetchPetStatus" in view and "from './api'" in view
    assert "fetch(" not in view
    assert "PetStatus" in types and "PetAction" in types and "PetWearItem" in types
    assert "play_pet_motion" in view and "saveWardrobe" in view and "WEAR_PARTS" in view
    assert "action-grid" in view and "moodRows" in view
    assert 'type="checkbox"' not in view and "toggle" not in view.lower()


def test_pet_sidecar_bundles_manifest_and_route():
    sidecar = (ROOT / "study_sidecar.py").read_text(encoding="utf-8")
    spec = (ROOT / "study_sidecar.spec").read_text(encoding="utf-8")
    builder = (ROOT / "build_sidecar.py").read_text(encoding="utf-8")

    assert "PetHub" in sidecar and "/api/pet/" in sidecar
    assert 'api_prefixes=("/api/study/", "/api/chat/", "/api/plugins/", "/api/pet/", "/api/agent/", "/api/settings/", "/api/qq/")' in sidecar
    assert "_pet_asset_datas" in spec and '"integrations.pet_hub"' in spec
    assert "/api/pet/status" in builder
