"""Canonical multi-asset & multi-country catalog + dynamic resolution for global/NSE/BSE symbols."""

import asyncio
import csv
from datetime import datetime, timezone
import gzip
import io
import json
import re
import time

import httpx
import yfinance as yf

from app.core.config import get_settings
from app.domain.models import AssetClass, DataStatus, Instrument, QuoteResponse

SUPPORTED_COUNTRIES: list[dict[str, str]] = [
    {"code": "IN", "name": "India (NSE & BSE)", "exchanges": "NSE, BSE"},
    {"code": "US", "name": "United States (NASDAQ & NYSE)", "exchanges": "NASDAQ, NYSE"},
    {"code": "UK", "name": "United Kingdom (London LSE)", "exchanges": "LSE"},
    {"code": "DE", "name": "Germany (Frankfurt / XETRA)", "exchanges": "XETRA"},
    {"code": "JP", "name": "Japan (Tokyo TSE)", "exchanges": "TSE"},
    {"code": "CA", "name": "Canada (Toronto TSX)", "exchanges": "TSX"},
    {"code": "HK", "name": "Hong Kong (HKEX)", "exchanges": "HKEX"},
    {"code": "AU", "name": "Australia (ASX)", "exchanges": "ASX"},
    {"code": "FR", "name": "France (Euronext Paris)", "exchanges": "EPA"},
    {"code": "SG", "name": "Singapore (SGX)", "exchanges": "SGX"},
    {"code": "KR", "name": "South Korea (KRX)", "exchanges": "KRX"},
    {"code": "CH", "name": "Switzerland (SIX)", "exchanges": "SIX"},
    {"code": "CRYPTO", "name": "Global Crypto (24/7 Real-Time)", "exchanges": "BINANCE"},
    {"code": "MACRO", "name": "Global Forex, Futures, Options & Bonds", "exchanges": "FX, CME, OPRA, FRED"},
    {"code": "ALL", "name": "All Markets Worldwide", "exchanges": "Global"},
]


def _eq(
    canon: str,
    name: str,
    exch: str,
    currency: str,
    yahoo_sym: str,
    country: str,
    sector: str = "",
    asset_class: AssetClass = AssetClass.EQUITY,
    tick_size: float = 0.01,
) -> Instrument:
    return Instrument(
        canonical_symbol=canon,
        name=name,
        asset_class=asset_class,
        exchange=exch,
        currency=currency,
        lot_size=1,
        tick_size=tick_size,
        provider_symbols={"yahoo": yahoo_sym},
        metadata={"country": country, "sector": sector},
    )


DEFAULT_INSTRUMENTS: list[Instrument] = [
    # --- INDIA (NSE & BSE) ---
    _eq("NSE:RELIANCE", "Reliance Industries Ltd (NSE)", "NSE", "INR", "RELIANCE.NS", "IN", "Energy & Telecom", tick_size=0.05),
    _eq("BSE:RELIANCE", "Reliance Industries Ltd (BSE)", "BSE", "INR", "RELIANCE.BO", "IN", "Energy & Telecom", tick_size=0.05),
    _eq("NSE:TCS", "Tata Consultancy Services Ltd (NSE)", "NSE", "INR", "TCS.NS", "IN", "IT Services", tick_size=0.05),
    _eq("BSE:TCS", "Tata Consultancy Services Ltd (BSE)", "BSE", "INR", "TCS.BO", "IN", "IT Services", tick_size=0.05),
    _eq("NSE:HDFCBANK", "HDFC Bank Ltd (NSE)", "NSE", "INR", "HDFCBANK.NS", "IN", "Banking", tick_size=0.05),
    _eq("NSE:INFY", "Infosys Ltd (NSE)", "NSE", "INR", "INFY.NS", "IN", "IT Services", tick_size=0.05),
    _eq("NSE:ICICIBANK", "ICICI Bank Ltd (NSE)", "NSE", "INR", "ICICIBANK.NS", "IN", "Banking", tick_size=0.05),
    _eq("NSE:SBIN", "State Bank of India (NSE)", "NSE", "INR", "SBIN.NS", "IN", "Banking", tick_size=0.05),
    _eq("NSE:BHARTIARTL", "Bharti Airtel Ltd (NSE)", "NSE", "INR", "BHARTIARTL.NS", "IN", "Telecom", tick_size=0.05),
    _eq("NSE:ITC", "ITC Ltd (NSE)", "NSE", "INR", "ITC.NS", "IN", "FMCG", tick_size=0.05),
    _eq("NSE:LT", "Larsen & Toubro Ltd (NSE)", "NSE", "INR", "LT.NS", "IN", "Infrastructure", tick_size=0.05),
    _eq("NSE:HINDUNILVR", "Hindustan Unilever Ltd (NSE)", "NSE", "INR", "HINDUNILVR.NS", "IN", "FMCG", tick_size=0.05),
    _eq("NSE:BAJFINANCE", "Bajaj Finance Ltd (NSE)", "NSE", "INR", "BAJFINANCE.NS", "IN", "NBFC", tick_size=0.05),
    _eq("NSE:TMCV", "Tata Motors Ltd (NSE)", "NSE", "INR", "TMCV.NS", "IN", "Automobiles", tick_size=0.05),
    _eq("NSE:MARUTI", "Maruti Suzuki India Ltd (NSE)", "NSE", "INR", "MARUTI.NS", "IN", "Automobiles", tick_size=0.05),
    _eq("NSE:AXISBANK", "Axis Bank Ltd (NSE)", "NSE", "INR", "AXISBANK.NS", "IN", "Banking", tick_size=0.05),
    _eq("NSE:KOTAKBANK", "Kotak Mahindra Bank Ltd (NSE)", "NSE", "INR", "KOTAKBANK.NS", "IN", "Banking", tick_size=0.05),
    _eq("NSE:SUNPHARMA", "Sun Pharmaceutical Industries Ltd (NSE)", "NSE", "INR", "SUNPHARMA.NS", "IN", "Pharma", tick_size=0.05),
    _eq("NSE:WIPRO", "Wipro Ltd (NSE)", "NSE", "INR", "WIPRO.NS", "IN", "IT Services", tick_size=0.05),
    _eq("NSE:HCLTECH", "HCL Technologies Ltd (NSE)", "NSE", "INR", "HCLTECH.NS", "IN", "IT Services", tick_size=0.05),
    _eq("NSE:TATAPOWER", "Tata Power Company Ltd (NSE)", "NSE", "INR", "TATAPOWER.NS", "IN", "Utilities", tick_size=0.05),
    _eq("NSE:ADANIENT", "Adani Enterprises Ltd (NSE)", "NSE", "INR", "ADANIENT.NS", "IN", "Conglomerate", tick_size=0.05),
    _eq("NSE:ASIANPAINT", "Asian Paints Ltd (NSE)", "NSE", "INR", "ASIANPAINT.NS", "IN", "Consumer", tick_size=0.05),
    _eq("NSE:TITAN", "Titan Company Ltd (NSE)", "NSE", "INR", "TITAN.NS", "IN", "Consumer", tick_size=0.05),
    _eq("NSE:ULTRACEMCO", "UltraTech Cement Ltd (NSE)", "NSE", "INR", "ULTRACEMCO.NS", "IN", "Materials", tick_size=0.05),
    _eq("NSE:NTPC", "NTPC Ltd (NSE)", "NSE", "INR", "NTPC.NS", "IN", "Power", tick_size=0.05),
    _eq("NSE:POWERGRID", "Power Grid Corporation of India (NSE)", "NSE", "INR", "POWERGRID.NS", "IN", "Utilities", tick_size=0.05),
    _eq("NSE:ONGC", "Oil & Natural Gas Corporation (NSE)", "NSE", "INR", "ONGC.NS", "IN", "Energy", tick_size=0.05),
    _eq("NSE:COALINDIA", "Coal India Ltd (NSE)", "NSE", "INR", "COALINDIA.NS", "IN", "Mining", tick_size=0.05),
    _eq("NSE:JSWSTEEL", "JSW Steel Ltd (NSE)", "NSE", "INR", "JSWSTEEL.NS", "IN", "Metals", tick_size=0.05),
    _eq("NSE:TATASTEEL", "Tata Steel Ltd (NSE)", "NSE", "INR", "TATASTEEL.NS", "IN", "Metals", tick_size=0.05),
    _eq("NSE:M&M", "Mahindra & Mahindra Ltd (NSE)", "NSE", "INR", "M&M.NS", "IN", "Automobiles", tick_size=0.05),
    _eq("NSE:BAJAJFINSV", "Bajaj Finserv Ltd (NSE)", "NSE", "INR", "BAJAJFINSV.NS", "IN", "Financials", tick_size=0.05),
    _eq("NSE:ETERNAL", "Eternal Ltd (Zomato) (NSE)", "NSE", "INR", "ETERNAL.NS", "IN", "Consumer Tech", tick_size=0.05),
    _eq("NSE:NIFTYBEES", "Nippon India ETF Nifty 50 BeES", "NSE", "INR", "NIFTYBEES.NS", "IN", "Index ETF", AssetClass.ETF, tick_size=0.01),
    _eq("NSE:BANKBEES", "Nippon India ETF Bank BeES", "NSE", "INR", "BANKBEES.NS", "IN", "Banking ETF", AssetClass.ETF, tick_size=0.01),
    _eq("NSE:GOLDBEES", "Nippon India ETF Gold BeES", "NSE", "INR", "GOLDBEES.NS", "IN", "Gold ETF", AssetClass.ETF, tick_size=0.01),
    _eq("NSE:SILVERBEES", "Nippon India Silver ETF", "NSE", "INR", "SILVERBEES.NS", "IN", "Silver ETF", AssetClass.ETF, tick_size=0.01),
    _eq("NSE:ITBEES", "Nippon India ETF Nifty IT", "NSE", "INR", "ITBEES.NS", "IN", "IT Sector ETF", AssetClass.ETF, tick_size=0.01),
    _eq("NSE:JUNIORBEES", "Nippon India ETF Nifty Next 50 Junior BeES", "NSE", "INR", "JUNIORBEES.NS", "IN", "Index ETF", AssetClass.ETF, tick_size=0.01),
    _eq("NSE:CPSEETF", "CPSE ETF (PSU Basket)", "NSE", "INR", "CPSEETF.NS", "IN", "PSU ETF", AssetClass.ETF, tick_size=0.01),
    _eq("NSE:NIFTY50", "NIFTY 50 Index (NSE)", "NSE", "INR", "^NSEI", "IN", "Benchmark Index", AssetClass.ETF, tick_size=0.05),
    _eq("NSE:BANKNIFTY", "NIFTY Bank Index (NSE)", "NSE", "INR", "^NSEBANK", "IN", "Benchmark Index", AssetClass.ETF, tick_size=0.05),
    _eq("NSE:FINNIFTY", "NIFTY Financial Services Index (NSE)", "NSE", "INR", "NIFTY_FIN_SERVICE.NS", "IN", "Benchmark Index", AssetClass.ETF, tick_size=0.05),
    _eq("NSE:MIDCPNIFTY", "NIFTY Midcap Select Index (NSE)", "NSE", "INR", "NIFTY_MID_SELECT.NS", "IN", "Benchmark Index", AssetClass.ETF, tick_size=0.05),
    _eq("BSE:SENSEX", "S&P BSE SENSEX Index (BSE)", "BSE", "INR", "^BSESN", "IN", "Benchmark Index", AssetClass.ETF, tick_size=0.05),
    _eq("BSE:BANKEX", "S&P BSE BANKEX Index (BSE)", "BSE", "INR", "BSE-BANK.BO", "IN", "Benchmark Index", AssetClass.ETF, tick_size=0.05),

    # --- UNITED STATES ---
    _eq("NASDAQ:AAPL", "Apple Inc.", "NASDAQ", "USD", "AAPL", "US", "Technology"),
    _eq("NASDAQ:NVDA", "NVIDIA Corporation", "NASDAQ", "USD", "NVDA", "US", "Semiconductors"),
    _eq("NASDAQ:MSFT", "Microsoft Corporation", "NASDAQ", "USD", "MSFT", "US", "Software"),
    _eq("NASDAQ:AMZN", "Amazon.com Inc.", "NASDAQ", "USD", "AMZN", "US", "E-Commerce & Cloud"),
    _eq("NASDAQ:GOOGL", "Alphabet Inc.", "NASDAQ", "USD", "GOOGL", "US", "Internet & AI"),
    _eq("NASDAQ:META", "Meta Platforms Inc.", "NASDAQ", "USD", "META", "US", "Social & AI"),
    _eq("NASDAQ:TSLA", "Tesla Inc.", "NASDAQ", "USD", "TSLA", "US", "EV & Energy"),
    _eq("NYSE:JPM", "JPMorgan Chase & Co.", "NYSE", "USD", "JPM", "US", "Banking"),
    _eq("NYSE:SPY", "SPDR S&P 500 ETF Trust", "NYSE", "USD", "SPY", "US", "S&P 500 ETF", AssetClass.ETF),
    _eq("NASDAQ:QQQ", "Invesco QQQ Trust (Nasdaq-100 ETF)", "NASDAQ", "USD", "QQQ", "US", "Nasdaq-100 ETF", AssetClass.ETF),
    _eq("NYSE:DIA", "SPDR Dow Jones Industrial Average ETF", "NYSE", "USD", "DIA", "US", "Dow Jones ETF", AssetClass.ETF),
    _eq("NYSE:IWM", "iShares Russell 2000 Small-Cap ETF", "NYSE", "USD", "IWM", "US", "Small Cap ETF", AssetClass.ETF),
    _eq("NYSE:GLD", "SPDR Gold Shares ETF", "NYSE", "USD", "GLD", "US", "Gold ETF", AssetClass.ETF),
    _eq("NYSE:SLV", "iShares Silver Trust ETF", "NYSE", "USD", "SLV", "US", "Silver ETF", AssetClass.ETF),

    # --- UNITED KINGDOM (LSE) ---
    _eq("LSE:AZN.L", "AstraZeneca PLC", "LSE", "GBP", "AZN.L", "UK", "Pharmaceuticals"),
    _eq("LSE:SHEL.L", "Shell PLC", "LSE", "GBP", "SHEL.L", "UK", "Energy"),
    _eq("LSE:HSBA.L", "HSBC Holdings PLC", "LSE", "GBP", "HSBA.L", "UK", "Banking"),
    _eq("LSE:ULVR.L", "Unilever PLC", "LSE", "GBP", "ULVR.L", "UK", "Consumer Goods"),
    _eq("LSE:BP.L", "BP p.l.c.", "LSE", "GBP", "BP.L", "UK", "Energy"),

    # --- GERMANY (XETRA) ---
    _eq("XETRA:SAP.DE", "SAP SE", "XETRA", "EUR", "SAP.DE", "DE", "Enterprise Software"),
    _eq("XETRA:SIE.DE", "Siemens AG", "XETRA", "EUR", "SIE.DE", "DE", "Industrial Tech"),
    _eq("XETRA:ALV.DE", "Allianz SE", "XETRA", "EUR", "ALV.DE", "DE", "Insurance"),
    _eq("XETRA:BMW.DE", "Bayerische Motoren Werke AG", "XETRA", "EUR", "BMW.DE", "DE", "Automobiles"),
    _eq("XETRA:MBG.DE", "Mercedes-Benz Group AG", "XETRA", "EUR", "MBG.DE", "DE", "Automobiles"),

    # --- JAPAN (TOKYO) ---
    _eq("TSE:7203.T", "Toyota Motor Corporation", "TSE", "JPY", "7203.T", "JP", "Automobiles"),
    _eq("TSE:6758.T", "Sony Group Corporation", "TSE", "JPY", "6758.T", "JP", "Electronics & Media"),
    _eq("TSE:9984.T", "SoftBank Group Corp.", "TSE", "JPY", "9984.T", "JP", "Tech Investment"),
    _eq("TSE:6861.T", "Keyence Corporation", "TSE", "JPY", "6861.T", "JP", "Automation"),
    _eq("TSE:8306.T", "Mitsubishi UFJ Financial Group", "TSE", "JPY", "8306.T", "JP", "Banking"),

    # --- CANADA (TSX) ---
    _eq("TSX:RY.TO", "Royal Bank of Canada", "TSX", "CAD", "RY.TO", "CA", "Banking"),
    _eq("TSX:SHOP.TO", "Shopify Inc.", "TSX", "CAD", "SHOP.TO", "CA", "E-Commerce"),
    _eq("TSX:TD.TO", "Toronto-Dominion Bank", "TSX", "CAD", "TD.TO", "CA", "Banking"),
    _eq("TSX:ENB.TO", "Enbridge Inc.", "TSX", "CAD", "ENB.TO", "CA", "Energy"),

    # --- HONG KONG (HKEX) ---
    _eq("HKEX:0700.HK", "Tencent Holdings Ltd", "HKEX", "HKD", "0700.HK", "HK", "Technology"),
    _eq("HKEX:9988.HK", "Alibaba Group Holding Ltd", "HKEX", "HKD", "9988.HK", "HK", "E-Commerce"),
    _eq("HKEX:1299.HK", "AIA Group Ltd", "HKEX", "HKD", "1299.HK", "HK", "Insurance"),
    _eq("HKEX:0005.HK", "HSBC Holdings (HK)", "HKEX", "HKD", "0005.HK", "HK", "Banking"),

    # --- AUSTRALIA (ASX) ---
    _eq("ASX:BHP.AX", "BHP Group Ltd", "ASX", "AUD", "BHP.AX", "AU", "Mining"),
    _eq("ASX:CBA.AX", "Commonwealth Bank of Australia", "ASX", "AUD", "CBA.AX", "AU", "Banking"),
    _eq("ASX:CSL.AX", "CSL Limited", "ASX", "AUD", "CSL.AX", "AU", "Biotech"),

    # --- FRANCE (EURONEXT PARIS) ---
    _eq("EPA:MC.PA", "LVMH Moët Hennessy Louis Vuitton", "EPA", "EUR", "MC.PA", "FR", "Luxury"),
    _eq("EPA:OR.PA", "L'Oréal S.A.", "EPA", "EUR", "OR.PA", "FR", "Consumer"),
    _eq("EPA:TTE.PA", "TotalEnergies SE", "EPA", "EUR", "TTE.PA", "FR", "Energy"),

    # --- SINGAPORE (SGX) ---
    _eq("SGX:D05.SI", "DBS Group Holdings Ltd", "SGX", "SGD", "D05.SI", "SG", "Banking"),
    _eq("SGX:O39.SI", "OCBC Ltd", "SGX", "SGD", "O39.SI", "SG", "Banking"),
    _eq("SGX:Z74.SI", "Singapore Telecommunications Ltd", "SGX", "SGD", "Z74.SI", "SG", "Telecom"),

    # --- SOUTH KOREA (KRX) ---
    _eq("KRX:005930.KS", "Samsung Electronics Co., Ltd.", "KRX", "KRW", "005930.KS", "KR", "Semiconductors"),
    _eq("KRX:000660.KS", "SK hynix Inc.", "KRX", "KRW", "000660.KS", "KR", "Semiconductors"),
    _eq("KRX:005380.KS", "Hyundai Motor Company", "KRX", "KRW", "005380.KS", "KR", "Automobiles"),

    # --- SWITZERLAND (SIX) ---
    _eq("SIX:NESN.SW", "Nestlé S.A.", "SIX", "CHF", "NESN.SW", "CH", "Consumer"),
    _eq("SIX:NOVN.SW", "Novartis AG", "SIX", "CHF", "NOVN.SW", "CH", "Pharmaceuticals"),
    _eq("SIX:ROG.SW", "Roche Holding AG", "SIX", "CHF", "ROG.SW", "CH", "Pharmaceuticals"),

    # --- CRYPTO (BINANCE REAL-TIME) ---
    Instrument(
        canonical_symbol="CRYPTO:BTCUSDT",
        name="Bitcoin / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.00001,
        tick_size=0.01,
        provider_symbols={"binance": "BTCUSDT", "yahoo": "BTC-USD", "coingecko": "bitcoin"},
        metadata={"country": "CRYPTO", "base": "BTC", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:ETHUSDT",
        name="Ethereum / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.0001,
        tick_size=0.01,
        provider_symbols={"binance": "ETHUSDT", "yahoo": "ETH-USD", "coingecko": "ethereum"},
        metadata={"country": "CRYPTO", "base": "ETH", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:SOLUSDT",
        name="Solana / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.01,
        tick_size=0.01,
        provider_symbols={"binance": "SOLUSDT", "yahoo": "SOL-USD"},
        metadata={"country": "CRYPTO", "base": "SOL", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:BNBUSDT",
        name="BNB / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.001,
        tick_size=0.01,
        provider_symbols={"binance": "BNBUSDT", "yahoo": "BNB-USD"},
        metadata={"country": "CRYPTO", "base": "BNB", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:XRPUSDT",
        name="XRP / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=1.0,
        tick_size=0.0001,
        provider_symbols={"binance": "XRPUSDT", "yahoo": "XRP-USD"},
        metadata={"country": "CRYPTO", "base": "XRP", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:ADAUSDT",
        name="Cardano / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=1.0,
        tick_size=0.0001,
        provider_symbols={"binance": "ADAUSDT", "yahoo": "ADA-USD"},
        metadata={"country": "CRYPTO", "base": "ADA", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:DOGEUSDT",
        name="Dogecoin / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=1.0,
        tick_size=0.0001,
        provider_symbols={"binance": "DOGEUSDT", "yahoo": "DOGE-USD"},
        metadata={"country": "CRYPTO", "base": "DOGE", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:AVAXUSDT",
        name="Avalanche / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.1,
        tick_size=0.01,
        provider_symbols={"binance": "AVAXUSDT", "yahoo": "AVAX-USD"},
        metadata={"country": "CRYPTO", "base": "AVAX", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:LINKUSDT",
        name="Chainlink / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.1,
        tick_size=0.01,
        provider_symbols={"binance": "LINKUSDT", "yahoo": "LINK-USD"},
        metadata={"country": "CRYPTO", "base": "LINK", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:DOTUSDT",
        name="Polkadot / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.1,
        tick_size=0.001,
        provider_symbols={"binance": "DOTUSDT", "yahoo": "DOT-USD"},
        metadata={"country": "CRYPTO", "base": "DOT", "quote": "USDT"},
    ),
    Instrument(
        canonical_symbol="CRYPTO:LTCUSDT",
        name="Litecoin / Tether USD",
        asset_class=AssetClass.CRYPTO,
        exchange="BINANCE",
        currency="USDT",
        lot_size=0.01,
        tick_size=0.01,
        provider_symbols={"binance": "LTCUSDT", "yahoo": "LTC-USD"},
        metadata={"country": "CRYPTO", "base": "LTC", "quote": "USDT"},
    ),

    # --- MACRO (FOREX, FUTURES, OPTIONS, BONDS) ---
    Instrument(
        canonical_symbol="FX:USDINR",
        name="US Dollar / Indian Rupee",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="INR",
        lot_size=1,
        tick_size=0.0025,
        provider_symbols={"yahoo": "USDINR=X", "frankfurter": "USD/INR"},
        metadata={"country": "MACRO", "base": "USD", "quote": "INR"},
    ),
    Instrument(
        canonical_symbol="FX:EURINR",
        name="Euro / Indian Rupee",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="INR",
        lot_size=1,
        tick_size=0.0025,
        provider_symbols={"yahoo": "EURINR=X", "frankfurter": "EUR/INR"},
        metadata={"country": "MACRO", "base": "EUR", "quote": "INR"},
    ),
    Instrument(
        canonical_symbol="FX:GBPINR",
        name="British Pound / Indian Rupee",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="INR",
        lot_size=1,
        tick_size=0.0025,
        provider_symbols={"yahoo": "GBPINR=X", "frankfurter": "GBP/INR"},
        metadata={"country": "MACRO", "base": "GBP", "quote": "INR"},
    ),
    Instrument(
        canonical_symbol="FX:JPYINR",
        name="Japanese Yen / Indian Rupee",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="INR",
        lot_size=1,
        tick_size=0.0025,
        provider_symbols={"yahoo": "JPYINR=X", "frankfurter": "JPY/INR"},
        metadata={"country": "MACRO", "base": "JPY", "quote": "INR"},
    ),
    Instrument(
        canonical_symbol="FX:EURUSD",
        name="Euro / US Dollar",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="USD",
        lot_size=1,
        tick_size=0.0001,
        provider_symbols={"yahoo": "EURUSD=X", "frankfurter": "EUR/USD"},
        metadata={"country": "MACRO", "base": "EUR", "quote": "USD"},
    ),
    Instrument(
        canonical_symbol="FX:GBPUSD",
        name="British Pound / US Dollar",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="USD",
        lot_size=1,
        tick_size=0.0001,
        provider_symbols={"yahoo": "GBPUSD=X", "frankfurter": "GBP/USD"},
        metadata={"country": "MACRO", "base": "GBP", "quote": "USD"},
    ),
    Instrument(
        canonical_symbol="FX:USDJPY",
        name="US Dollar / Japanese Yen",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="JPY",
        lot_size=1,
        tick_size=0.01,
        provider_symbols={"yahoo": "USDJPY=X", "frankfurter": "USD/JPY"},
        metadata={"country": "MACRO", "base": "USD", "quote": "JPY"},
    ),
    Instrument(
        canonical_symbol="FX:AUDUSD",
        name="Australian Dollar / US Dollar",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="USD",
        lot_size=1,
        tick_size=0.0001,
        provider_symbols={"yahoo": "AUDUSD=X", "frankfurter": "AUD/USD"},
        metadata={"country": "MACRO", "base": "AUD", "quote": "USD"},
    ),
    Instrument(
        canonical_symbol="FX:USDCAD",
        name="US Dollar / Canadian Dollar",
        asset_class=AssetClass.FOREX,
        exchange="FX",
        currency="CAD",
        lot_size=1,
        tick_size=0.0001,
        provider_symbols={"yahoo": "USDCAD=X", "frankfurter": "USD/CAD"},
        metadata={"country": "MACRO", "base": "USD", "quote": "CAD"},
    ),
    Instrument(
        canonical_symbol="CME:ES_FUT",
        name="E-mini S&P 500 Front Future",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=0.25,
        provider_symbols={"yahoo": "ES=F"},
        metadata={"country": "MACRO", "contract_multiplier": 50, "settlement": "cash"},
    ),
    Instrument(
        canonical_symbol="CME:NQ_FUT",
        name="E-mini Nasdaq-100 Front Future",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=0.25,
        provider_symbols={"yahoo": "NQ=F"},
        metadata={"country": "MACRO", "contract_multiplier": 20, "settlement": "cash"},
    ),
    Instrument(
        canonical_symbol="CME:YM_FUT",
        name="E-mini Dow Jones ($5) Future",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=1.0,
        provider_symbols={"yahoo": "YM=F"},
        metadata={"country": "MACRO", "contract_multiplier": 5, "settlement": "cash"},
    ),
    Instrument(
        canonical_symbol="COMEX:GC_FUT",
        name="Gold Front Month Futures",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=0.1,
        provider_symbols={"yahoo": "GC=F"},
        metadata={"country": "MACRO", "commodity": "Gold"},
    ),
    Instrument(
        canonical_symbol="COMEX:SI_FUT",
        name="Silver Front Month Futures",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=0.005,
        provider_symbols={"yahoo": "SI=F"},
        metadata={"country": "MACRO", "commodity": "Silver"},
    ),
    Instrument(
        canonical_symbol="NYMEX:CL_FUT",
        name="WTI Crude Oil Futures",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=0.01,
        provider_symbols={"yahoo": "CL=F"},
        metadata={"country": "MACRO", "commodity": "Crude Oil"},
    ),
    Instrument(
        canonical_symbol="NYMEX:NG_FUT",
        name="Henry Hub Natural Gas Futures",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=0.001,
        provider_symbols={"yahoo": "NG=F"},
        metadata={"country": "MACRO", "commodity": "Natural Gas"},
    ),
    Instrument(
        canonical_symbol="COMEX:HG_FUT",
        name="High Grade Copper Futures",
        asset_class=AssetClass.FUTURE,
        exchange="CME",
        currency="USD",
        lot_size=1,
        tick_size=0.0005,
        provider_symbols={"yahoo": "HG=F"},
        metadata={"country": "MACRO", "commodity": "Copper"},
    ),
    Instrument(
        canonical_symbol="NSE:NIFTY_FUT_REF",
        name="NIFTY 50 Index Futures Proxy",
        asset_class=AssetClass.FUTURE,
        exchange="NSE",
        currency="INR",
        lot_size=25,
        tick_size=0.05,
        provider_symbols={"yahoo": "^NSEI"},
        metadata={"country": "IN", "underlying": "NSE:NIFTY50"},
    ),
    Instrument(
        canonical_symbol="NSE:BANKNIFTY_FUT_REF",
        name="BANK NIFTY Index Futures Proxy",
        asset_class=AssetClass.FUTURE,
        exchange="NSE",
        currency="INR",
        lot_size=15,
        tick_size=0.05,
        provider_symbols={"yahoo": "^NSEBANK"},
        metadata={"country": "IN", "underlying": "BANKNIFTY"},
    ),
    Instrument(
        canonical_symbol="OPRA:SPY_OPT_CHAIN",
        name="SPY Options Chain (Underlying: SPY)",
        asset_class=AssetClass.OPTION,
        exchange="OPRA",
        currency="USD",
        lot_size=100,
        tick_size=0.01,
        provider_symbols={"yahoo": "SPY", "yahoo_chain": "SPY"},
        metadata={"country": "MACRO", "underlying": "NYSE:SPY", "style": "American"},
    ),
    Instrument(
        canonical_symbol="OPRA:QQQ_OPT_CHAIN",
        name="QQQ Nasdaq-100 Options Chain",
        asset_class=AssetClass.OPTION,
        exchange="OPRA",
        currency="USD",
        lot_size=100,
        tick_size=0.01,
        provider_symbols={"yahoo": "QQQ", "yahoo_chain": "QQQ"},
        metadata={"country": "MACRO", "underlying": "NASDAQ:QQQ", "style": "American"},
    ),
    Instrument(
        canonical_symbol="OPRA:NVDA_OPT_CHAIN",
        name="NVIDIA Options Chain",
        asset_class=AssetClass.OPTION,
        exchange="OPRA",
        currency="USD",
        lot_size=100,
        tick_size=0.01,
        provider_symbols={"yahoo": "NVDA", "yahoo_chain": "NVDA"},
        metadata={"country": "MACRO", "underlying": "NASDAQ:NVDA", "style": "American"},
    ),
    Instrument(
        canonical_symbol="OPRA:AAPL_OPT_CHAIN",
        name="Apple Options Chain",
        asset_class=AssetClass.OPTION,
        exchange="OPRA",
        currency="USD",
        lot_size=100,
        tick_size=0.01,
        provider_symbols={"yahoo": "AAPL", "yahoo_chain": "AAPL"},
        metadata={"country": "MACRO", "underlying": "NASDAQ:AAPL", "style": "American"},
    ),
    Instrument(
        canonical_symbol="OPRA:TSLA_OPT_CHAIN",
        name="Tesla Options Chain",
        asset_class=AssetClass.OPTION,
        exchange="OPRA",
        currency="USD",
        lot_size=100,
        tick_size=0.01,
        provider_symbols={"yahoo": "TSLA", "yahoo_chain": "TSLA"},
        metadata={"country": "MACRO", "underlying": "NASDAQ:TSLA", "style": "American"},
    ),
    Instrument(
        canonical_symbol="OPRA:MSFT_OPT_CHAIN",
        name="Microsoft Options Chain",
        asset_class=AssetClass.OPTION,
        exchange="OPRA",
        currency="USD",
        lot_size=100,
        tick_size=0.01,
        provider_symbols={"yahoo": "MSFT", "yahoo_chain": "MSFT"},
        metadata={"country": "MACRO", "underlying": "NASDAQ:MSFT", "style": "American"},
    ),
    Instrument(
        canonical_symbol="NSE:NIFTY_OPT_REF",
        name="NIFTY 50 Index Options Underlying",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=25,
        tick_size=0.05,
        provider_symbols={"yahoo": "^NSEI"},
        metadata={"country": "IN", "underlying": "NSE:NIFTY50", "style": "European"},
    ),
    Instrument(
        canonical_symbol="NSE:BANKNIFTY_OPT_REF",
        name="BANK NIFTY Options Underlying",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=30,
        tick_size=0.05,
        provider_symbols={"yahoo": "^NSEBANK"},
        metadata={"country": "IN", "underlying": "NSE:BANKNIFTY", "fno_symbol": "BANKNIFTY", "style": "European"},
    ),
    Instrument(
        canonical_symbol="NSE:RELIANCE_OPT_REF",
        name="RELIANCE NSE Stock Options",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=500,
        tick_size=0.05,
        provider_symbols={"yahoo": "RELIANCE.NS"},
        metadata={"country": "IN", "underlying": "NSE:RELIANCE", "fno_symbol": "RELIANCE", "style": "European"},
    ),
    Instrument(
        canonical_symbol="NSE:HDFCBANK_OPT_REF",
        name="HDFC Bank NSE Stock Options",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=550,
        tick_size=0.05,
        provider_symbols={"yahoo": "HDFCBANK.NS"},
        metadata={"country": "IN", "underlying": "NSE:HDFCBANK", "fno_symbol": "HDFCBANK", "style": "European"},
    ),
    Instrument(
        canonical_symbol="NSE:TCS_OPT_REF",
        name="TCS NSE Stock Options",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=175,
        tick_size=0.05,
        provider_symbols={"yahoo": "TCS.NS"},
        metadata={"country": "IN", "underlying": "NSE:TCS", "fno_symbol": "TCS", "style": "European"},
    ),
    Instrument(
        canonical_symbol="NSE:INFY_OPT_REF",
        name="Infosys NSE Stock Options",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=400,
        tick_size=0.05,
        provider_symbols={"yahoo": "INFY.NS"},
        metadata={"country": "IN", "underlying": "NSE:INFY", "fno_symbol": "INFY", "style": "European"},
    ),
    Instrument(
        canonical_symbol="NSE:ICICIBANK_OPT_REF",
        name="ICICI Bank NSE Stock Options",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=700,
        tick_size=0.05,
        provider_symbols={"yahoo": "ICICIBANK.NS"},
        metadata={"country": "IN", "underlying": "NSE:ICICIBANK", "fno_symbol": "ICICIBANK", "style": "European"},
    ),
    Instrument(
        canonical_symbol="NSE:SBIN_OPT_REF",
        name="State Bank of India NSE Stock Options",
        asset_class=AssetClass.OPTION,
        exchange="NSE",
        currency="INR",
        lot_size=750,
        tick_size=0.05,
        provider_symbols={"yahoo": "SBIN.NS"},
        metadata={"country": "IN", "underlying": "NSE:SBIN", "fno_symbol": "SBIN", "style": "European"},
    ),
    Instrument(
        canonical_symbol="US:UST10Y",
        name="US 10-Year Treasury Yield / Bond Benchmark",
        asset_class=AssetClass.BOND,
        exchange="FRED/CBOE",
        currency="USD",
        lot_size=1,
        tick_size=0.001,
        provider_symbols={"fred": "DGS10", "yahoo": "^TNX"},
        metadata={"country": "MACRO", "tenor": "10Y", "type": "sovereign_yield"},
    ),
    Instrument(
        canonical_symbol="US:UST30Y",
        name="US 30-Year Treasury Yield Benchmark",
        asset_class=AssetClass.BOND,
        exchange="FRED/CBOE",
        currency="USD",
        lot_size=1,
        tick_size=0.001,
        provider_symbols={"fred": "DGS30", "yahoo": "^TYX"},
        metadata={"country": "MACRO", "tenor": "30Y", "type": "sovereign_yield"},
    ),
    Instrument(
        canonical_symbol="US:UST05Y",
        name="US 5-Year Treasury Yield Benchmark",
        asset_class=AssetClass.BOND,
        exchange="FRED/CBOE",
        currency="USD",
        lot_size=1,
        tick_size=0.001,
        provider_symbols={"fred": "DGS5", "yahoo": "^FVX"},
        metadata={"country": "MACRO", "tenor": "5Y", "type": "sovereign_yield"},
    ),
    Instrument(
        canonical_symbol="US:UST13W",
        name="US 13-Week T-Bill Yield",
        asset_class=AssetClass.BOND,
        exchange="FRED/CBOE",
        currency="USD",
        lot_size=1,
        tick_size=0.001,
        provider_symbols={"fred": "DTB3", "yahoo": "^IRX"},
        metadata={"country": "MACRO", "tenor": "3M", "type": "sovereign_yield"},
    ),
    Instrument(
        canonical_symbol="US:TLT_BOND",
        name="iShares 20+ Year US Treasury Bond ETF",
        asset_class=AssetClass.BOND,
        exchange="NASDAQ",
        currency="USD",
        lot_size=1,
        tick_size=0.01,
        provider_symbols={"yahoo": "TLT"},
        metadata={"country": "MACRO", "type": "treasury_bond_etf"},
    ),
    Instrument(
        canonical_symbol="US:IEF_BOND",
        name="iShares 7-10 Year US Treasury Bond ETF",
        asset_class=AssetClass.BOND,
        exchange="NASDAQ",
        currency="USD",
        lot_size=1,
        tick_size=0.01,
        provider_symbols={"yahoo": "IEF"},
        metadata={"country": "MACRO", "type": "treasury_bond_etf"},
    ),
    Instrument(
        canonical_symbol="US:BND_BOND",
        name="Vanguard Total Bond Market ETF",
        asset_class=AssetClass.BOND,
        exchange="NASDAQ",
        currency="USD",
        lot_size=1,
        tick_size=0.01,
        provider_symbols={"yahoo": "BND"},
        metadata={"country": "MACRO", "type": "investment_grade_bond_etf"},
    ),
    Instrument(
        canonical_symbol="US:HYG_BOND",
        name="iShares iBoxx High Yield Corporate Bond ETF",
        asset_class=AssetClass.BOND,
        exchange="NYSE",
        currency="USD",
        lot_size=1,
        tick_size=0.01,
        provider_symbols={"yahoo": "HYG"},
        metadata={"country": "MACRO", "type": "corporate_bond_etf"},
    ),
]

_VALID_TICKER_RE = re.compile(r"^[A-Z0-9.=^_&-]{1,28}$")
_DISCOVERED_INSTRUMENTS: dict[str, Instrument] = {}

_GLOBAL_EXCHANGES = {
    "NASDAQ", "NYSE", "AMEX", "ARCA", "BATS", "NMS", "NYQ", "NGM", "ASE", "PCX",
    "LSE", "LON", "LONDON", "FRA", "GER", "XETRA", "ETR", "TOR", "TSX", "TYO", "TSE", "JPX",
    "HKG", "HKEX", "ASX", "SES", "SGX", "PAR", "EPA", "SWX", "SIX", "KRX", "KOSPI", "GLOBAL",
}

_COUNTRY_SUFFIXES: dict[str, tuple[str, ...]] = {
    "IN": (".NS", ".BO"),
    "UK": (".L",),
    "DE": (".DE", ".F"),
    "JP": (".T",),
    "CA": (".TO", ".V"),
    "HK": (".HK",),
    "AU": (".AX",),
    "FR": (".PA",),
    "SG": (".SI",),
    "KR": (".KS", ".KQ"),
    "CH": (".SW",),
}


def get_instruments_by_country(country_code: str) -> list[Instrument]:
    code = country_code.strip().upper()
    if code == "ALL":
        return DEFAULT_INSTRUMENTS
    return [
        inst
        for inst in DEFAULT_INSTRUMENTS
        if str(inst.metadata.get("country", "")).upper() == code
    ]


def get_instrument_by_symbol(canonical_symbol: str) -> Instrument | None:
    """Resolve a catalog symbol, discovered search symbol, or valid NSE/BSE/Global ticker."""
    raw = canonical_symbol.strip().upper()
    for inst in DEFAULT_INSTRUMENTS:
        if inst.canonical_symbol.upper() == raw:
            return inst

    if raw in _DISCOVERED_INSTRUMENTS:
        return _DISCOVERED_INSTRUMENTS[raw]

    if raw.endswith(".NS"):
        ticker = raw[:-3]
        if _VALID_TICKER_RE.match(ticker):
            return _eq(f"NSE:{ticker}", f"{ticker} (NSE)", "NSE", "INR", f"{ticker}.NS", "IN", tick_size=0.05)
    if raw.endswith(".BO"):
        ticker = raw[:-3]
        if _VALID_TICKER_RE.match(ticker):
            return _eq(f"BSE:{ticker}", f"{ticker} (BSE)", "BSE", "INR", f"{ticker}.BO", "IN", tick_size=0.05)

    if ":" not in raw:
        return None
    prefix, ticker = raw.split(":", 1)
    if prefix in ("NFO", "BFO"):
        from app.engines.india_fno_master import build_option_instrument

        return build_option_instrument(raw)
    if not _VALID_TICKER_RE.match(ticker):
        return None

    if prefix == "NSE":
        return _eq(f"NSE:{ticker}", f"{ticker} (NSE Equity)", "NSE", "INR", f"{ticker}.NS", "IN", tick_size=0.05)
    if prefix == "BSE":
        return _eq(f"BSE:{ticker}", f"{ticker} (BSE Equity)", "BSE", "INR", f"{ticker}.BO", "IN", tick_size=0.05)
    if prefix in _GLOBAL_EXCHANGES:
        return _eq(f"{prefix}:{ticker}", f"{ticker} ({prefix})", prefix, "USD", ticker, "GLOBAL")
    if prefix == "CRYPTO" and ticker.endswith("USDT"):
        return Instrument(
            canonical_symbol=f"CRYPTO:{ticker}",
            name=f"{ticker[:-4]} / USDT",
            asset_class=AssetClass.CRYPTO,
            exchange="BINANCE",
            currency="USDT",
            lot_size=0.0001,
            tick_size=0.01,
            provider_symbols={"binance": ticker, "yahoo": f"{ticker[:-4]}-USD"},
            metadata={"country": "CRYPTO", "dynamic": True},
        )
    return None


def _matches_country(sym: str, exch_code: str, country: str | None) -> bool:
    if not country or country.upper() in ("ALL", "MACRO"):
        return True
    c = country.upper()
    if c == "US":
        return "." not in sym and "=" not in sym and "-" not in sym and exch_code in ("NASDAQ", "NYSE", "NMS", "NYQ", "NGM", "ASE", "PCX", "BTS", "GLOBAL")
    if c == "CRYPTO":
        return sym.endswith("-USD") or sym.endswith("USDT")
    suffixes = _COUNTRY_SUFFIXES.get(c)
    if not suffixes:
        return True
    return any(sym.endswith(s) for s in suffixes)


def _search_yahoo_sync(query: str, country: str | None = None, limit: int = 16) -> list[Instrument]:
    q = query.strip()
    if not q:
        return get_instruments_by_country(country or "ALL")[:limit]

    results: list[Instrument] = []
    seen: set[str] = set()

    q_up = q.upper()
    pool = get_instruments_by_country(country) if country else DEFAULT_INSTRUMENTS
    for inst in pool:
        if q_up in inst.canonical_symbol.upper() or q_up in inst.name.upper():
            results.append(inst)
            seen.add(inst.canonical_symbol)

    try:
        search = yf.Search(q, max_results=max(limit, 15))
        for item in search.quotes or []:
            sym = str(item.get("symbol", "")).upper()
            shortname = str(item.get("shortname") or item.get("longname") or sym)
            qtype = str(item.get("quoteType", "")).upper()
            if not sym or qtype not in ("EQUITY", "ETF", "INDEX", "CRYPTOCURRENCY", "CURRENCY"):
                continue

            raw_exch = str(item.get("exchDisp") or item.get("exchange") or "GLOBAL").upper()
            exch = re.sub(r"[^A-Z0-9]", "", raw_exch) or "GLOBAL"

            if not _matches_country(sym, exch, country):
                continue

            if sym.endswith(".NS"):
                inst = _eq(
                    f"NSE:{sym[:-3]}",
                    f"{shortname} (NSE)",
                    "NSE",
                    "INR",
                    sym,
                    "IN",
                    str(item.get("sector") or ""),
                    AssetClass.ETF if qtype == "ETF" else AssetClass.EQUITY,
                    tick_size=0.05,
                )
            elif sym.endswith(".BO"):
                inst = _eq(
                    f"BSE:{sym[:-3]}",
                    f"{shortname} (BSE)",
                    "BSE",
                    "INR",
                    sym,
                    "IN",
                    str(item.get("sector") or ""),
                    AssetClass.ETF if qtype == "ETF" else AssetClass.EQUITY,
                    tick_size=0.05,
                )
            else:
                ac = (
                    AssetClass.ETF
                    if qtype == "ETF"
                    else AssetClass.CRYPTO
                    if qtype == "CRYPTOCURRENCY"
                    else AssetClass.FOREX
                    if qtype == "CURRENCY"
                    else AssetClass.EQUITY
                )
                canon = f"{exch}:{sym}"
                curr = (
                    "INR" if sym.endswith("INR=X")
                    else "GBP" if sym.endswith(".L")
                    else "EUR" if (sym.endswith(".DE") or sym.endswith(".PA"))
                    else "JPY" if sym.endswith(".T")
                    else "CAD" if sym.endswith(".TO")
                    else "HKD" if sym.endswith(".HK")
                    else "AUD" if sym.endswith(".AX")
                    else "SGD" if sym.endswith(".SI")
                    else "KRW" if sym.endswith(".KS")
                    else "CHF" if sym.endswith(".SW")
                    else "USD"
                )
                inst = _eq(canon, shortname, exch, curr, sym, country or "GLOBAL", str(item.get("sector") or ""), ac)

            if inst.canonical_symbol not in seen:
                _DISCOVERED_INSTRUMENTS[inst.canonical_symbol.upper()] = inst
                results.append(inst)
                seen.add(inst.canonical_symbol)
    except Exception:
        pass

    clean_q = re.sub(r"[^A-Z0-9]", "", q_up)
    if clean_q and len(clean_q) <= 15 and (not country or country.upper() in ("IN", "ALL")):
        for exch, suffix in (("NSE", ".NS"), ("BSE", ".BO")):
            canon = f"{exch}:{clean_q}"
            if canon not in seen:
                inst = _eq(canon, f"{clean_q} ({exch} Direct Lookup)", exch, "INR", f"{clean_q}{suffix}", "IN", tick_size=0.05)
                _DISCOVERED_INSTRUMENTS[canon] = inst
                results.append(inst)
                seen.add(canon)

    return results[:limit]


async def search_instruments(query: str, country: str | None = None, limit: int = 16) -> list[Instrument]:
    return await asyncio.to_thread(_search_yahoo_sync, query, country, limit)


_COUNTRY_TO_YF_REGION: dict[str, str | list[str]] = {
    "IN": "in",
    "US": "us",
    "UK": "gb",
    "DE": "de",
    "JP": "jp",
    "CA": "ca",
    "HK": "hk",
    "AU": "au",
    "FR": "fr",
    "SG": "sg",
    "KR": "kr",
    "CH": "ch",
    "ALL": ["in", "us", "gb", "de", "jp", "hk", "ca", "au"],
}

_DIRECTORY_CACHE: dict[tuple[str, str, int, int], tuple[float, dict]] = {}
_DIRECTORY_TTL_SECONDS = 120
_SCREENER_STATS_CACHE: dict[str, dict] = {}


def get_cached_screener_stats(canonical_symbol: str) -> dict | None:
    return _SCREENER_STATS_CACHE.get(canonical_symbol.strip().upper())


def _store_screener_stats(canonical_symbol: str, item: dict) -> None:
    stats = {
        "sector": item.get("sector"),
        "industry": item.get("industry"),
        "market_cap": item.get("marketCap"),
        "pe_trailing": item.get("trailingPE"),
        "pe_forward": item.get("forwardPE"),
        "price_to_book": item.get("priceToBook"),
        "eps_trailing": item.get("epsTrailingTwelveMonths"),
        "dividend_yield": item.get("dividendYield"),
        "fifty_two_week_high": item.get("fiftyTwoWeekHigh"),
        "fifty_two_week_low": item.get("fiftyTwoWeekLow"),
    }
    clean = {k: v for k, v in stats.items() if v is not None}
    if clean:
        _SCREENER_STATS_CACHE[canonical_symbol.strip().upper()] = clean


def _quote_from_screener_item(item: dict, inst: Instrument) -> QuoteResponse | None:
    price = item.get("regularMarketPrice")
    if price is None:
        return None
    try:
        rmt = item.get("regularMarketTime")
        as_of_dt = (
            datetime.fromtimestamp(int(rmt), tz=timezone.utc)
            if isinstance(rmt, (int, float)) and rmt > 1_000_000_000
            else None
        )
        fresh = bool(as_of_dt and (datetime.now(timezone.utc) - as_of_dt).total_seconds() <= 120.0)
        return QuoteResponse(
            canonical_symbol=inst.canonical_symbol,
            asset_class=inst.asset_class,
            currency=str(item.get("currency") or inst.currency).upper(),
            source="yahoo_screener",
            status=DataStatus.OK if fresh else DataStatus.DELAYED,
            is_delayed=not fresh,
            price=round(float(price), 6),
            open_price=round(float(item["regularMarketOpen"]), 6) if item.get("regularMarketOpen") else None,
            day_high=round(float(item["regularMarketDayHigh"]), 6) if item.get("regularMarketDayHigh") else None,
            day_low=round(float(item["regularMarketDayLow"]), 6) if item.get("regularMarketDayLow") else None,
            prev_close=round(float(item["regularMarketPreviousClose"]), 6) if item.get("regularMarketPreviousClose") else None,
            change_pct=round(float(item["regularMarketChangePercent"]), 4) if item.get("regularMarketChangePercent") is not None else None,
            volume=float(item["regularMarketVolume"]) if item.get("regularMarketVolume") is not None else None,
            as_of=as_of_dt,
        )
    except Exception:
        return None


_MASTER_LIST_TTL_SECONDS = 21600.0
_NSE_MASTER_CACHE: tuple[float, list[Instrument]] | None = None
_BSE_MASTER_CACHE: tuple[float, list[Instrument]] | None = None
_SEC_MASTER_CACHE: tuple[float, list[Instrument]] | None = None
_COINGECKO_CACHE: tuple[float, list[Instrument]] | None = None
_SCREENER_COOLDOWN_UNTIL: float = 0.0


def _fetch_spark_initial_quotes(instruments: list[Instrument]) -> list[dict]:
    """Fetch live quotes for the first 20 instruments in 1 single HTTP v7/spark call."""
    subset = [i for i in instruments if i.provider_symbols.get("yahoo")][:20]
    if not subset:
        return []
    sym_map: dict[str, list[Instrument]] = {}
    for inst in subset:
        y = str(inst.provider_symbols["yahoo"]).upper()
        sym_map.setdefault(y, []).append(inst)
    try:
        resp = httpx.get(
            "https://query1.finance.yahoo.com/v7/finance/spark",
            params={"symbols": ",".join(sym_map.keys()), "range": "1d", "interval": "5m"},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=5.0,
        )
        if resp.status_code != 200:
            return []
        out: list[dict] = []
        now_dt = datetime.now(timezone.utc)
        for item in (resp.json().get("spark") or {}).get("result") or []:
            sym_key = str(item.get("symbol", "")).upper()
            arr = item.get("response") or []
            if not sym_key or not arr:
                continue
            meta = arr[0].get("meta") or {}
            price = meta.get("regularMarketPrice")
            if price is None:
                continue
            prev = meta.get("chartPreviousClose") or meta.get("previousClose")
            chg_pct = ((float(price) - float(prev)) / float(prev) * 100.0) if prev and float(prev) > 0 else None
            ts = meta.get("regularMarketTime")
            as_of = datetime.fromtimestamp(int(ts), tz=timezone.utc) if ts else now_dt
            for inst in sym_map.get(sym_key, []):
                out.append(
                    QuoteResponse(
                        canonical_symbol=inst.canonical_symbol,
                        asset_class=inst.asset_class,
                        currency=str(meta.get("currency") or inst.currency).upper(),
                        source="yahoo_finance",
                        status=DataStatus.OK,
                        is_delayed=False,
                        price=round(float(price), 6),
                        open_price=round(float(meta["regularMarketOpen"]), 6) if meta.get("regularMarketOpen") else None,
                        day_high=round(float(meta["regularMarketDayHigh"]), 6) if meta.get("regularMarketDayHigh") else None,
                        day_low=round(float(meta["regularMarketDayLow"]), 6) if meta.get("regularMarketDayLow") else None,
                        prev_close=round(float(prev), 6) if prev else None,
                        change_pct=round(chg_pct, 4) if chg_pct is not None else None,
                        volume=float(meta["regularMarketVolume"]) if meta.get("regularMarketVolume") is not None else None,
                        as_of=as_of,
                    ).model_dump(mode="json")
                )
        return out
    except Exception:
        return []


def _get_nse_master_instruments() -> list[Instrument]:
    """Load full NSE equity master (~2,600+ stocks) from official NSE archives + F&O baseline."""
    global _NSE_MASTER_CACHE
    now = time.monotonic()
    if _NSE_MASTER_CACHE and (now - _NSE_MASTER_CACHE[0]) < _MASTER_LIST_TTL_SECONDS:
        return _NSE_MASTER_CACHE[1]

    ordered: list[Instrument] = []
    seen: set[str] = set()

    for inst in get_instruments_by_country("IN"):
        if inst.canonical_symbol not in seen:
            seen.add(inst.canonical_symbol)
            ordered.append(inst)

    try:
        from app.engines.india_fno_master import _INDIA_FNO_BASELINES

        for sym in _INDIA_FNO_BASELINES:
            canon = f"NSE:{sym}"
            if canon not in seen:
                seen.add(canon)
                inst = _eq(canon, f"{sym} (NSE F&O)", "NSE", "INR", f"{sym}.NS", "IN", tick_size=0.05)
                _DISCOVERED_INSTRUMENTS[canon] = inst
                ordered.append(inst)
    except Exception:
        pass

    csv_text = ""
    for url in (
        "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
        "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
    ):
        try:
            resp = httpx.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                timeout=12.0,
                follow_redirects=True,
            )
            if resp.status_code == 200 and "SYMBOL" in resp.text[:200]:
                csv_text = resp.text
                break
        except Exception:
            continue

    if csv_text:
        reader = csv.DictReader(io.StringIO(csv_text))
        for row in reader:
            sym = str(row.get("SYMBOL") or "").strip().upper()
            name = str(row.get("NAME OF COMPANY") or sym).strip()
            series = str(row.get(" SERIES") or row.get("SERIES") or "EQ").strip().upper()
            if not sym or series not in ("EQ", "BE", "BZ", "SM", "ST"):
                continue
            canon = f"NSE:{sym}"
            if canon in seen:
                continue
            seen.add(canon)
            inst = _eq(canon, name, "NSE", "INR", f"{sym}.NS", "IN", tick_size=0.05)
            _DISCOVERED_INSTRUMENTS[canon] = inst
            ordered.append(inst)

    if len(ordered) > 100:
        _NSE_MASTER_CACHE = (now, ordered)
    return ordered


def _get_bse_master_instruments() -> list[Instrument]:
    """Load full BSE listed equity master (~12,000+ stocks) from Upstox official public CDN."""
    global _BSE_MASTER_CACHE
    now = time.monotonic()
    if _BSE_MASTER_CACHE and (now - _BSE_MASTER_CACHE[0]) < _MASTER_LIST_TTL_SECONDS:
        return _BSE_MASTER_CACHE[1]

    ordered: list[Instrument] = []
    seen: set[str] = set()

    for inst in get_instruments_by_country("IN"):
        if inst.exchange == "BSE" and inst.canonical_symbol not in seen:
            seen.add(inst.canonical_symbol)
            ordered.append(inst)

    try:
        resp = httpx.get(
            "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz",
            headers={"User-Agent": "PretellTerminal/1.0"},
            timeout=15.0,
        )
        resp.raise_for_status()
        raw_items = json.loads(gzip.decompress(resp.content))
        eq_items = [
            d for d in raw_items
            if d.get("segment") == "BSE_EQ" and d.get("trading_symbol")
        ]
        # Prioritize main-board Group A/B/EQ stocks first, then T/X/XT
        priority = {"A": 0, "B": 1, "EQ": 2, "T": 3, "X": 4, "XT": 5}
        eq_items.sort(key=lambda d: (priority.get(str(d.get("instrument_type", "")).upper(), 9), str(d.get("trading_symbol", ""))))

        for d in eq_items:
            sym = str(d.get("trading_symbol") or "").strip().upper()
            if not sym or not re.match(r"^[A-Z0-9&_-]{1,20}$", sym):
                continue
            canon = f"BSE:{sym}"
            if canon in seen:
                continue
            seen.add(canon)
            name = str(d.get("name") or sym).strip()
            inst = _eq(canon, name, "BSE", "INR", f"{sym}.BO", "IN", tick_size=0.05)
            _DISCOVERED_INSTRUMENTS[canon] = inst
            ordered.append(inst)
        if len(ordered) > 100:
            _BSE_MASTER_CACHE = (now, ordered)
    except Exception:
        pass
    return ordered


def _get_sec_us_instruments() -> list[Instrument]:
    """Load full US listed equity master (~10,000+ stocks) from SEC EDGAR company_tickers.json."""
    global _SEC_MASTER_CACHE
    now = time.monotonic()
    if _SEC_MASTER_CACHE and (now - _SEC_MASTER_CACHE[0]) < _MASTER_LIST_TTL_SECONDS:
        return _SEC_MASTER_CACHE[1]

    ordered: list[Instrument] = []
    seen: set[str] = set()
    for inst in get_instruments_by_country("US"):
        if inst.canonical_symbol not in seen:
            seen.add(inst.canonical_symbol)
            ordered.append(inst)

    try:
        resp = httpx.get(
            "https://www.sec.gov/files/company_tickers.json",
            headers={"User-Agent": "PretellTerminal/1.0 contact@pretell.app"},
            timeout=12.0,
        )
        resp.raise_for_status()
        data = resp.json()
        for entry in data.values():
            ticker = str(entry.get("ticker") or "").strip().upper()
            title = str(entry.get("title") or ticker).strip()
            if not ticker or len(ticker) > 12:
                continue
            canon = f"US:{ticker}"
            if canon in seen:
                continue
            seen.add(canon)
            yahoo_sym = ticker.replace(".", "-")
            inst = _eq(canon, title, "NASDAQ", "USD", yahoo_sym, "US", tick_size=0.01)
            _DISCOVERED_INSTRUMENTS[canon] = inst
            ordered.append(inst)
        if len(ordered) > 100:
            _SEC_MASTER_CACHE = (now, ordered)
    except Exception:
        pass
    return ordered


def _get_coingecko_crypto_instruments() -> list[Instrument]:
    """Load top 250 crypto assets from CoinGecko when Binance API is geo-blocked (HTTP 451)."""
    global _COINGECKO_CACHE
    now = time.monotonic()
    if _COINGECKO_CACHE and (now - _COINGECKO_CACHE[0]) < _MASTER_LIST_TTL_SECONDS:
        return _COINGECKO_CACHE[1]

    ordered: list[Instrument] = []
    seen: set[str] = set()
    for inst in get_instruments_by_country("CRYPTO"):
        if inst.canonical_symbol not in seen:
            seen.add(inst.canonical_symbol)
            ordered.append(inst)

    try:
        resp = httpx.get(
            "https://api.coingecko.com/api/v3/coins/markets",
            params={"vs_currency": "usd", "order": "market_cap_desc", "per_page": 250, "page": 1},
            headers={"User-Agent": "PretellTerminal/1.0"},
            timeout=10.0,
        )
        resp.raise_for_status()
        for coin in resp.json():
            base = str(coin.get("symbol") or "").strip().upper()
            name = str(coin.get("name") or base).strip()
            if not base or base in ("USDT", "USDC", "DAI", "FDUSD", "TUSD"):
                continue
            sym = f"{base}USDT"
            canon = f"CRYPTO:{sym}"
            if canon in seen:
                continue
            seen.add(canon)
            inst = Instrument(
                canonical_symbol=canon,
                name=f"{name} ({base}/USD)",
                asset_class=AssetClass.CRYPTO,
                exchange="BINANCE",
                currency="USDT",
                lot_size=0.0001,
                tick_size=0.01,
                provider_symbols={"binance": sym, "yahoo": f"{base}-USD"},
                metadata={"country": "CRYPTO", "base": base, "quote": "USDT"},
            )
            _DISCOVERED_INSTRUMENTS[canon] = inst
            ordered.append(inst)
        if len(ordered) > 20:
            _COINGECKO_CACHE = (now, ordered)
    except Exception:
        pass
    return ordered


def _fetch_country_directory_sync(
    country_code: str, offset: int = 0, limit: int = 250, exchange: str | None = None
) -> dict:
    code = country_code.strip().upper()
    exch_filter = (exchange or "").strip().upper()
    cache_key = (code, exch_filter or "ALL", offset, limit)
    now = time.monotonic()
    cached = _DIRECTORY_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _DIRECTORY_TTL_SECONDS:
        return cached[1]

    if code == "CRYPTO":
        try:
            resp = httpx.get("https://api.binance.com/api/v3/exchangeInfo", timeout=8.0)
            resp.raise_for_status()
            all_usdt = [
                s
                for s in resp.json().get("symbols", [])
                if s.get("quoteAsset") == "USDT" and s.get("status") == "TRADING"
            ]
            total = len(all_usdt)
            page = all_usdt[offset : offset + limit]
            instruments: list[Instrument] = []
            for s in page:
                sym = str(s["symbol"]).upper()
                base = str(s.get("baseAsset", sym[:-4])).upper()
                canon = f"CRYPTO:{sym}"
                inst = Instrument(
                    canonical_symbol=canon,
                    name=f"{base} / Tether USD",
                    asset_class=AssetClass.CRYPTO,
                    exchange="BINANCE",
                    currency="USDT",
                    lot_size=0.0001,
                    tick_size=0.01,
                    provider_symbols={"binance": sym, "yahoo": f"{base}-USD"},
                    metadata={"country": "CRYPTO", "base": base, "quote": "USDT"},
                )
                _DISCOVERED_INSTRUMENTS[canon] = inst
                instruments.append(inst)
            payload = {
                "country": code,
                "total": total,
                "offset": offset,
                "limit": limit,
                "has_more": (offset + len(instruments)) < total,
                "source": "binance_exchange_info",
                "instruments": [i.model_dump() for i in instruments],
                "initial_quotes": [],
            }
            _DIRECTORY_CACHE[cache_key] = (now, payload)
            return payload
        except Exception:
            cg_list = _get_coingecko_crypto_instruments()
            if len(cg_list) > 20:
                total = len(cg_list)
                page_items = cg_list[offset : offset + limit]
                payload = {
                    "country": code,
                    "total": total,
                    "offset": offset,
                    "limit": limit,
                    "has_more": (offset + len(page_items)) < total,
                    "source": "coingecko_markets",
                    "instruments": [i.model_dump() for i in page_items],
                    "initial_quotes": [],
                }
                _DIRECTORY_CACHE[cache_key] = (now, payload)
                return payload

    region = _COUNTRY_TO_YF_REGION.get(code)
    global _SCREENER_COOLDOWN_UNTIL
    skip_screener = (
        get_settings().engine_env.lower() == "production"
        and code in ("IN", "US", "ALL")
    )
    if region and not skip_screener and now >= _SCREENER_COOLDOWN_UNTIL:
        regions_list = [region] if isinstance(region, str) else list(region)
        clauses = [yf.EquityQuery("is-in", ["region", *regions_list])]
        if exch_filter == "NSE":
            clauses.append(yf.EquityQuery("eq", ["exchange", "NSI"]))
        elif exch_filter == "BSE":
            clauses.append(yf.EquityQuery("eq", ["exchange", "BSE"]))
        query = clauses[0] if len(clauses) == 1 else yf.EquityQuery("and", clauses)

        target_limit = min(max(limit, 25), 500)
        quotes: list[dict] = []
        total = 0

        for chunk_offset in range(offset, offset + target_limit, 250):
            chunk_size = min(250, offset + target_limit - chunk_offset)
            res = None
            try:
                res = yf.screen(
                    query,
                    size=chunk_size,
                    offset=chunk_offset,
                    sortField="intradaymarketcap",
                    sortAsc=False,
                )
            except Exception:
                res = None
            if not res or not (res.get("quotes") or []):
                _SCREENER_COOLDOWN_UNTIL = time.monotonic() + 300.0
                break
            chunk_quotes = res.get("quotes") or []
            total = max(total, int(res.get("total") or 0))
            quotes.extend(chunk_quotes)
            if len(chunk_quotes) < chunk_size:
                break

        instruments: list[Instrument] = []
        initial_quotes: list[dict] = []
        seen_canon: set[str] = set()

        # On first page, ensure key indices/ETFs stay pinned for quick switching
        if offset == 0 and exch_filter in ("", "ALL", "NSE", "BSE"):
            for b_inst in get_instruments_by_country("IN" if code == "IN" else code):
                if exch_filter and b_inst.exchange != exch_filter:
                    continue
                if b_inst.asset_class in (AssetClass.ETF, AssetClass.OPTION):
                    if b_inst.canonical_symbol not in seen_canon:
                        seen_canon.add(b_inst.canonical_symbol)
                        instruments.append(b_inst)

        for item in quotes:
            sym = str(item.get("symbol", "")).upper()
            if not sym:
                continue
            shortname = str(item.get("shortName") or item.get("longName") or sym)
            raw_exch = str(item.get("fullExchangeName") or item.get("exchange") or code).upper()
            exch = re.sub(r"[^A-Z0-9]", "", raw_exch) or code
            if sym.endswith(".NS"):
                canon = f"NSE:{sym[:-3]}"
                exch = "NSE"
                inst_country = "IN"
            elif sym.endswith(".BO"):
                canon = f"BSE:{sym[:-3]}"
                exch = "BSE"
                inst_country = "IN"
            else:
                canon = f"{exch}:{sym}"
                inst_country = (
                    "US" if exch in ("NASDAQ", "NYSE", "NMS", "NYQ", "NGM", "ASE", "PCX")
                    else "UK" if sym.endswith(".L")
                    else "DE" if sym.endswith(".DE")
                    else "JP" if sym.endswith(".T")
                    else "HK" if sym.endswith(".HK")
                    else "CA" if sym.endswith(".TO")
                    else "AU" if sym.endswith(".AX")
                    else code
                )

            if canon in seen_canon:
                continue
            seen_canon.add(canon)

            curr = str(item.get("currency") or ("INR" if inst_country == "IN" else "USD")).upper()
            inst = _eq(
                canon,
                shortname,
                exch,
                curr,
                sym,
                inst_country,
                str(item.get("sector") or ""),
                AssetClass.ETF if str(item.get("quoteType", "")).upper() == "ETF" else AssetClass.EQUITY,
                tick_size=0.05 if inst_country == "IN" else 0.01,
            )
            _DISCOVERED_INSTRUMENTS[canon.upper()] = inst
            _store_screener_stats(canon, item)
            instruments.append(inst)
            q_obj = _quote_from_screener_item(item, inst)
            if q_obj is not None:
                initial_quotes.append(q_obj.model_dump(mode="json"))

        if quotes:
            total_out = max(total, offset + len(quotes))
            payload = {
                "country": code,
                "exchange": exch_filter or None,
                "total": total_out,
                "offset": offset,
                "limit": target_limit,
                "has_more": (offset + len(quotes)) < total_out,
                "source": "yahoo_screener",
                "instruments": [i.model_dump() for i in instruments],
                "initial_quotes": initial_quotes,
            }
            _DIRECTORY_CACHE[cache_key] = (now, payload)
            return payload

    # Cloud-resilient official master fallbacks when Yahoo screener is rate-limited on datacenter IPs
    if code == "IN":
        if exch_filter == "BSE":
            in_full = _get_bse_master_instruments()
            src_name = "bse_official_master"
        elif exch_filter == "NSE":
            in_full = [i for i in _get_nse_master_instruments() if i.exchange.upper() == "NSE"]
            src_name = "nse_official_master"
        else:
            nse_list = _get_nse_master_instruments()
            bse_list = _get_bse_master_instruments()
            # Keep top NSE blue-chips & F&O first, then append BSE stocks
            in_full = []
            seen_in: set[str] = set()
            for inst in (*nse_list, *bse_list):
                if inst.canonical_symbol not in seen_in:
                    seen_in.add(inst.canonical_symbol)
                    in_full.append(inst)
            src_name = "nse_bse_master"

        if len(in_full) > len(get_instruments_by_country("IN")):
            page_items = in_full[offset : offset + limit]
            init_q = _fetch_spark_initial_quotes(page_items) if offset == 0 else []
            payload = {
                "country": code,
                "exchange": exch_filter or None,
                "total": len(in_full),
                "offset": offset,
                "limit": limit,
                "has_more": (offset + len(page_items)) < len(in_full),
                "source": src_name,
                "instruments": [i.model_dump() for i in page_items],
                "initial_quotes": init_q,
            }
            _DIRECTORY_CACHE[cache_key] = (now, payload)
            return payload

    if code == "US":
        us_full = _get_sec_us_instruments()
        if len(us_full) > len(get_instruments_by_country("US")):
            page_items = us_full[offset : offset + limit]
            init_q = _fetch_spark_initial_quotes(page_items) if offset == 0 else []
            payload = {
                "country": code,
                "exchange": exch_filter or None,
                "total": len(us_full),
                "offset": offset,
                "limit": limit,
                "has_more": (offset + len(page_items)) < len(us_full),
                "source": "sec_edgar_master",
                "instruments": [i.model_dump() for i in page_items],
                "initial_quotes": init_q,
            }
            _DIRECTORY_CACHE[cache_key] = (now, payload)
            return payload

    if code == "ALL":
        combined: list[Instrument] = []
        seen_all: set[str] = set()
        for inst in [*get_instruments_by_country("ALL"), *_get_nse_master_instruments(), *_get_sec_us_instruments()]:
            if exch_filter and inst.exchange.upper() != exch_filter:
                continue
            if inst.canonical_symbol not in seen_all:
                seen_all.add(inst.canonical_symbol)
                combined.append(inst)
        if len(combined) > len(DEFAULT_INSTRUMENTS):
            page_items = combined[offset : offset + limit]
            payload = {
                "country": code,
                "exchange": exch_filter or None,
                "total": len(combined),
                "offset": offset,
                "limit": limit,
                "has_more": (offset + len(page_items)) < len(combined),
                "source": "global_master_fallback",
                "instruments": [i.model_dump() for i in page_items],
                "initial_quotes": [],
            }
            _DIRECTORY_CACHE[cache_key] = (now, payload)
            return payload

    # Final fallback only when all external masters fail transiently (NOT cached so next request retries live!)
    baseline = get_instruments_by_country(code)
    if exch_filter:
        baseline = [i for i in baseline if i.exchange.upper() == exch_filter]
    page_items = baseline[offset : offset + limit]
    return {
        "country": code,
        "exchange": exch_filter or None,
        "total": len(baseline),
        "offset": offset,
        "limit": limit,
        "has_more": (offset + len(page_items)) < len(baseline),
        "source": "catalog_baseline",
        "instruments": [i.model_dump() for i in page_items],
        "initial_quotes": [],
    }


async def fetch_country_directory(
    country_code: str, offset: int = 0, limit: int = 250, exchange: str | None = None
) -> dict:
    return await asyncio.to_thread(_fetch_country_directory_sync, country_code, offset, limit, exchange)


async def prewarm_catalog_masters() -> None:
    """Pre-warm NSE, BSE, and US equity master lists in background on server startup."""
    try:
        await asyncio.gather(
            asyncio.to_thread(_get_nse_master_instruments),
            asyncio.to_thread(_get_bse_master_instruments),
            asyncio.to_thread(_get_sec_us_instruments),
            return_exceptions=True,
        )
    except Exception:
        pass
