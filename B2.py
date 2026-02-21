import yfinance as yf
import pandas as pd
import pandas_ta as ta
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta

# --- CONFIGURATION ---
TICKER = "BEP"       # Ticker (ex: BEP, BEP-UN.TO)
LOOKBACK_DAYS = 365  # Historique pour le calcul
FIB_LOOKBACK = 60    # Fenêtre pour le Swing High/Low

def analyze_and_plot(ticker):
    print(f"--- Analyse & Graphique pour {ticker} ---")
    
    # 1. Récupération des données
    end_date = datetime.now()
    start_date = end_date - timedelta(days=LOOKBACK_DAYS)
    
    # Téléchargement
    df = yf.download(ticker, start=start_date, end=end_date, progress=False)
    
    if df.empty:
        print("Erreur : Pas de données.")
        return

    # --- CORRECTIF YFINANCE (MultiIndex) ---
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    # ---------------------------------------

    # 2. Calcul des Indicateurs
    df['EMA_200'] = ta.ema(df['Close'], length=200)
    df['EMA_50'] = ta.ema(df['Close'], length=50)
    df['RSI'] = ta.rsi(df['Close'], length=14)
    
    # 3. Niveaux de Fibonacci (Swing récent)
    recent_data = df.tail(FIB_LOOKBACK)
    swing_high = recent_data['High'].max()
    swing_low = recent_data['Low'].min()
    
    fib_range = swing_high - swing_low
    fib_05 = swing_high - (0.5 * fib_range)
    fib_618 = swing_high - (0.618 * fib_range)
    
    last_price = df['Close'].iloc[-1]
    
    # --- AFFICHAGE CONSOLE ---
    print(f"Prix Actuel : {last_price:.2f} $")
    print(f"Golden Pocket (Zone d'Achat) : [{fib_05:.2f} $ - {fib_618:.2f} $]")
    print(f"RSI Actuel : {df['RSI'].iloc[-1]:.2f}")

    # --- VISUALISATION (Matplotlib) ---
    plt.style.use('bmh') # Style propre (Business/Finance)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), gridspec_kw={'height_ratios': [3, 1]})
    
    # GRAPHIQUE 1 : PRIX & ZONES
    # Tracer le prix et les EMAs
    ax1.plot(df.index, df['Close'], label='Prix', color='black', linewidth=1)
    ax1.plot(df.index, df['EMA_50'], label='EMA 50 (Support Dyn)', color='blue', alpha=0.6, linestyle='--')
    ax1.plot(df.index, df['EMA_200'], label='EMA 200 (Trend)', color='orange', alpha=0.8)
    
    # Dessiner la "Golden Pocket" (Zone verte entre 0.5 et 0.618)
    # On l'étend sur tout le graphique pour voir les réactions passées, ou juste sur la fin
    ax1.axhspan(fib_618, fib_05, color='green', alpha=0.2, label='Golden Pocket (Buy Zone)')
    
    # Lignes Swing High / Low
    ax1.axhline(swing_high, color='red', linestyle=':', alpha=0.5, label='Swing High')
    ax1.axhline(swing_low, color='green', linestyle=':', alpha=0.5, label='Swing Low')
    
    ax1.set_title(f"{ticker} - Structure de Marché (SMC) & Zones d'Intérêt")
    ax1.set_ylabel("Prix ($)")
    ax1.legend(loc='upper left')
    
    # GRAPHIQUE 2 : RSI
    ax2.plot(df.index, df['RSI'], label='RSI (14)', color='purple')
    ax2.axhline(70, color='red', linestyle='--', alpha=0.5)
    ax2.axhline(30, color='green', linestyle='--', alpha=0.5)
    ax2.axhspan(30, 70, color='gray', alpha=0.1) # Zone neutre
    ax2.set_ylabel("RSI")
    ax2.set_title("Momentum")
    
    plt.tight_layout()
    plt.show()

# Exécution
if __name__ == "__main__":
    analyze_and_plot(TICKER)
