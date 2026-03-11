# CrowdQuant SDK for Python

Official SDK for the CrowdQuant platform. This package helps contributors load features, format ML forecasts, and securely submit them to the platform for scoring and ensembling.

## Installation

```bash
pip install crowdquant-sdk
```

## Basic Usage

### 1. Initialize the Client
```python
from crowdquant import CrowdQuantClient

# For local development
client = CrowdQuantClient(base_url="http://localhost:8000")

# Fetch active cycle
cycle = client.get_current_cycle()
cycle_id = cycle['id']
```

### 2. Format and Submit Predictions
The SDK supports native Python lists, dictionaries, and Pandas DataFrames.

#### Example: Using Pandas
```python
import pandas as pd

# Load your model and generate predictions
# Results should have 'asset' (ticker) and 'probability' (0.0 to 1.0)
df = pd.DataFrame({
    'asset': ['BTC/USD', 'ETH/USD', 'SOL/USD'],
    'probability': [0.68, 0.52, 0.44]
})

# Submit
user_id = "your-user-uuid" # You get this from the CrowdQuant dashboard
response = client.submit(
    cycle_id=cycle_id,
    user_id=user_id,
    predictions=df
)

print(f"Submission status: {response['status']}")
```

#### Example: Using Native Objects
```python
from crowdquant import Prediction

predictions = [
    Prediction(asset="BTC/USD", probability=0.72),
    Prediction(asset="ETH/USD", probability=0.55),
]

client.submit(cycle_id=cycle_id, user_id=user_id, predictions=predictions)
```

## Advanced Features

### Automatic Compression
The SDK automatically compresses your prediction payload using `gzip` and generates a `SHA-256` hash to ensure integrity during transport. This matches the platform's high-throughput storage requirement.

### Idempotency
To prevent accidental double-submissions (e.g., on network retry), you can provide an unique `idempotency_key`:

```python
client.submit(
    cycle_id=cycle_id, 
    user_id=user_id, 
    predictions=df, 
    idempotency_key="unique-request-id-123"
)
```

## License
MIT
