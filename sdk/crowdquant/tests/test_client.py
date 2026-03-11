import pytest
import pandas as pd
import gzip
import orjson
import hashlib
from crowdquant import CrowdQuantClient, Prediction

def test_normalize_predictions_list_dict():
    client = CrowdQuantClient()
    preds = [{"asset": "BTC/USD", "probability": 0.5}]
    normalized = client._normalize_predictions(preds)
    assert normalized == preds

def test_normalize_predictions_list_obj():
    client = CrowdQuantClient()
    preds = [Prediction(asset="BTC/USD", probability=0.5)]
    normalized = client._normalize_predictions(preds)
    assert normalized == [{"asset": "BTC/USD", "probability": 0.5}]

def test_normalize_predictions_dataframe():
    client = CrowdQuantClient()
    df = pd.DataFrame({"asset": ["BTC/USD"], "probability": [0.5]})
    normalized = client._normalize_predictions(df)
    assert normalized == [{"asset": "BTC/USD", "probability": 0.5}]

def test_normalize_predictions_invalid():
    client = CrowdQuantClient()
    with pytest.raises(TypeError):
        client._normalize_predictions("invalid")

def test_submission_payload_logic(monkeypatch):
    """Verify the compression and hashing logic matches backend expectations."""
    client = CrowdQuantClient(base_url="http://mock")
    
    # Mocking requests.Session.post to capture the payload
    class MockResponse:
        def __init__(self):
            self.status_code = 202
        def json(self):
            return {"status": "accepted"}

    def mock_post(self, url, json, headers, timeout):
        # Verify the structure of the JSON sent to the API
        assert "cycle_id" in json
        assert "user_id" in json
        assert "payload" in json  # Hex string
        assert "payload_hash" in json
        
        # Decompress and verify content
        compressed = bytes.fromhex(json["payload"])
        assert hashlib.sha256(compressed).hexdigest() == json["payload_hash"]
        
        decompressed = gzip.decompress(compressed)
        data = orjson.loads(decompressed)
        assert data["predictions"][0]["asset"] == "BTC/USD"
        
        return MockResponse()

    monkeypatch.setattr("requests.Session.post", mock_post)
    
    client.submit(
        cycle_id="test-cycle",
        user_id="test-user",
        predictions=[{"asset": "BTC/USD", "probability": 0.5}]
    )
