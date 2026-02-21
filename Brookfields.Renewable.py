import yfinance as yf
import pandas as pd
import pandas_ta as ta
import numpy as np
from datetime import datetime, timedelta

# Configuration
# Utilisez "BEP" (NYSE) ou "BEP-UN.TO" (Toronto)
TICKER = "BEP" 
LOOKBACK_DAYS = 365 
FIB_LOOKBACK = 60

def analyze_market_structure(ticker):
    print(f"--- Analyse SMC pour {ticker} ---")
    
    # 1. Récupération des données
    end_date = datetime.now()
    start_date = end_date - timedelta(days=LOOKBACK_DAYS)
    
    # Téléchargement
    df = yf.download(ticker, start=start_date, end=end_date, progress=False)
    
    if df.empty:
        print("Erreur : Pas de données récupérées.")
        return

    # --- CORRECTIF ESSENTIEL POUR YFINANCE ---
    # Si les colonnes sont en "MultiIndex" (ex: Price, Ticker), on garde seulement le niveau 'Price'
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    # -----------------------------------------

    # 2. Calcul des Indicateurs Techniques
    # EMA 200 (Tendance long terme) & EMA 50
    df['EMA_200'] = ta.ema(df['Close'], length=200)
    df['EMA_50'] = ta.ema(df['Close'], length=50)
    
    # RSI (Momentum)
    df['RSI'] = ta.rsi(df['Close'], length=14)
    
    # Volume Moyen
    df['Vol_Avg'] = ta.sma(df['Volume'], length=20)
    
    # 3. Calcul des Niveaux de Fibonacci (Dernier Swing)
    recent_data = df.tail(FIB_LOOKBACK)
    swing_high = recent_data['High'].max()
    swing_low = recent_data['Low'].min()
    
    fib_range = swing_high - swing_low
    fib_05 = swing_high - (0.5 * fib_range)
    fib_618 = swing_high - (0.618 * fib_range)
    
    # 4. Analyse de la Dernière Bougie
    last_row = df.iloc[-1]
    
    # On force la conversion en float pour éviter les erreurs de type Series
    current_price = float(last_row['Close'])
    ema_200 = float(last_row['EMA_200']) if not pd.isna(last_row['EMA_200']) else 0
    
    # --- LOGIQUE DE DÉCISION ---
    
    # A. Filtre de Tendance
    trend_bullish = current_price > ema_200
    
    # B. Détection du "Dip" (Repli)
    distance_from_high = (swing_high - current_price) / swing_high * 100
    in_golden_pocket = (current_price <= fib_05 * 1.02) and (current_price >= fib_618 * 0.98)
    
    # C. Volume Institutionnel
    # On compare les valeurs brutes (values) pour éviter les erreurs d'index
    recent_vol = df['Volume'].tail(5).values
    recent_avg = df['Vol_Avg'].tail(5).values
    recent_vol_spike = np.any(recent_vol > (recent_avg * 1.5))

    # --- AFFICHAGE DU RAPPORT ---
    print(f"Prix Actuel : {current_price:.2f} $")
    print(f"Tendance de Fond (EMA 200) : {'HAUSSIÈRE 🟢' if trend_bullish else 'BAISSIÈRE 🔴'}")
    print(f"RSI (14) : {last_row['RSI']:.2f}")
    
    print("\n--- ZONES CLÉS (SMC) ---")
    print(f"Dernier Sommet (Swing High) : {swing_high:.2f} $")
    print(f"Golden Pocket (0.5 - 0.618) : [{fib_05:.2f} $ - {fib_618:.2f} $]")
    
    print("\n--- DIAGNOSTIC ---")
    if trend_bullish:
        if in_golden_pocket:
            print("🚀 SIGNAL : LE PRIX EST DANS LA GOLDEN POCKET !")
            print("Action : Surveiller une bougie de rejet (Pinbar) H4 pour entrer.")
        elif current_price < swing_high and 40 < last_row['RSI'] < 60:
            print("👀 SURVEILLANCE : Repli sain en cours. Attendre la zone Fib.")
        elif last_row['RSI'] > 70:
            print("⚠️ ATTENTION : Surchauffe (Overbought). Ne pas acheter maintenant.")
        else:
            print("ℹ️ STATUS : Pas de signal clair immédiat.")
            
        if recent_vol_spike:
            print("✅ CONFIRMATION : Volume institutionnel détecté récemment.")
    else:
        print("⛔️ IGNORER : Tendance baissière (Prix < EMA 200).")

# Exécution
if __name__ == "__main__":
    analyze_market_structure(TICKER)
