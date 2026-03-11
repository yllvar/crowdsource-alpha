import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any

import aiohttp
import pandas as pd
import numpy as np

logger = logging.getLogger("ingestor")

class BinanceIngestor:
    """Fetches OHLCV data from Binance Public API."""
    
    BASE_URL = "https://api.binance.com/api/v3"

    def __init__(self, session: aiohttp.ClientSession):
        self.session = session

    async def fetch_klines(self, ticker: str, interval: str = "1h", limit: int = 100) -> pd.DataFrame:
        """Fetch klines (candlesticks) for a ticker."""
        symbol = ticker.replace("/", "")
        url = f"{self.BASE_URL}/klines"
        params = {
            "symbol": symbol,
            "interval": interval,
            "limit": limit
        }
        
        async with self.session.get(url, params=params) as response:
            if response.status != 200:
                text = await response.text()
                logger.error(f"Failed to fetch klines for {symbol}: {text}")
                response.raise_for_status()
            
            data = await response.json()
            
        df = pd.DataFrame(data, columns=[
            "timestamp", "open", "high", "low", "close", "volume",
            "close_time", "quote_asset_volume", "number_of_trades",
            "taker_buy_base_asset_volume", "taker_buy_quote_asset_volume", "ignore"
        ])
        
        # Convert types
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
            
        return df

class FeatureGenerator:
    """Generates features from OHLCV data."""

    @staticmethod
    def generate_features(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
        """Compute basic technical features for participants."""
        df = df.sort_values("timestamp")
        
        features = pd.DataFrame({"timestamp": df["timestamp"]})
        features["ticker"] = ticker
        
        # 1. Returns
        features["return_1h"] = df["close"].pct_change(1)
        features["return_4h"] = df["close"].pct_change(4)
        features["return_24h"] = df["close"].pct_change(24)
        
        # 2. Volatility (Rolling Std of returns)
        features["volatility_24h"] = df["close"].pct_change().rolling(window=24).std()
        
        # 3. Momentum (RSI estimate)
        delta = df["close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        features["rsi_14h"] = 100 - (100 / (1 + rs))
        
        # 4. Relative Volume
        features["rel_volume_24h"] = df["volume"] / df["volume"].rolling(window=24).mean()
        
        # 5. MA Crossover
        features["ma_cross"] = df["close"].rolling(window=7).mean() / df["close"].rolling(window=25).mean()
        
        return features.dropna()

async def ingest_market_data(tickers: List[str]) -> pd.DataFrame:
    """Orchestrate ingestion and feature generation for a list of tickers."""
    all_features = []
    
    async with aiohttp.ClientSession() as session:
        ingestor = BinanceIngestor(session)
        gen = FeatureGenerator()
        
        for ticker in tickers:
            try:
                df = await ingestor.fetch_klines(ticker, limit=100)
                ticker_features = gen.generate_features(df, ticker)
                # Take only the latest row for each asset as the "current" features
                all_features.append(ticker_features.iloc[-1:])
            except Exception as e:
                logger.error(f"Error processing {ticker}: {e}")
                
    if not all_features:
        return pd.DataFrame()
        
    return pd.concat(all_features, ignore_index=True)
