import httpx
import pytest

from app import gateway


@pytest.mark.parametrize("fault", ["rejection", "timeout", "unknown503", "slow"])
def test_one_charge_unless_explicitly_rejected(monkeypatch, fault):
    calls = []
    monkeypatch.setattr(gateway.config, "BACKUP_GATEWAY_URL", "http://standby")
    if fault == "slow":
        monkeypatch.setattr(gateway.config, "GATEWAY_TIMEOUT_SECONDS", 0)

    def post(url, **kwargs):
        calls.append(url)
        request = httpx.Request("POST", url)
        if len(calls) == 1:
            if fault == "timeout":
                raise httpx.ReadTimeout("ambiguous")
            if fault != "slow":
                code = "GATEWAY_DOWN" if fault == "rejection" else "PROXY_ERROR"
                return httpx.Response(503, json={"code": code}, request=request)
        return httpx.Response(200, json={**kwargs["json"], "status": "APPROVED"}, request=request)

    monkeypatch.setattr(httpx, "post", post)
    if fault in ("timeout", "unknown503"):
        with pytest.raises(httpx.HTTPError):
            gateway.charge("b", 35, "cid")
    else:
        assert gateway.charge("b", 35, "cid")["status"] == "APPROVED"
    assert len(calls) == (2 if fault == "rejection" else 1)
