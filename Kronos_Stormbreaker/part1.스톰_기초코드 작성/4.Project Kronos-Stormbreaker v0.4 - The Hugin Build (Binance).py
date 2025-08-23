# =============================================================================
#       Project Kronos-Stormbreaker v0.4 - The Hugin Build (Binance)
# =============================================================================
#
# 작성자: 투자 및 코딩 전문가 제시(Jesi)
#
# v0.4 (Hugin) 변경점:
#   - [4/8] '후긴/서퍼' 통합 엔진: '검성'의 '반동 저격' 로직을 스톰브레이커의
#     핵심 공격 시스템으로 완벽하게 구현. Stoch RSI의 K/D선 교차 확인으로
#     신호의 신뢰도를 강화.
#   - 단기 과열을 감지하기 위해, '서퍼' 엔진을 '1시간봉 20 EMA' 이격도
#     기준으로 재설계하여 탑재.
#   - 메인 루프에 '후긴/서퍼' 엔진을 통합하여, 매 사이클마다 각 자산의
#     공격 가능성을 분석하고 보고하는 기능 완성.
#
# -----------------------------------------------------------------------------

# =============================================================================
# 섹션 1: 환경 설정 및 라이브러리 임포트
# -----------------------------------------------------------------------------
# (이전 Munin 빌드와 동일)
import ccxt.async_support as ccxt; import pandas as pd; import pandas_ta as ta; import time; import os; import logging; import requests; import json; from dotenv import load_dotenv; import numpy as np; import asyncio

load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', handlers=[logging.FileHandler("kronos_stormbreaker_v0-4_hugin.log"), logging.StreamHandler()])
API_KEY = os.environ.get('BINANCE_API_KEY'); SECRET_KEY = os.environ.get('BINANCE_SECRET_KEY'); DISCORD_WEBHOOK_URL = os.environ.get('DISCORD_WEBHOOK_URL')
if not all([API_KEY, SECRET_KEY, DISCORD_WEBHOOK_URL]) or "당신의" in DISCORD_WEBHOOK_URL: exit()

# =============================================================================
# 섹션 2: '스톰브레이커' 군단 파라미터 정의
# -----------------------------------------------------------------------------
CONFIG = {
    "symbols": ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'XRP/USDT', 'ADA/USDT'], "leverage": 10,
    "state_file_path": 'kronos_stormbreaker_state.json',
    "intervals": {'main_loop': 60, 'oracle': 3600, 'harmonic': 900, 'heartbeat': 120, 'api_delay': 0.2},
    "timeframes": {'macro': '1h', 'tactic': '15m', 'execution': '3m'},
    "engines": {
        "surfer": {"enabled": True, "timeframe": "1h", "ema_period": 20, "score_threshold_warn": 15} # 1h 20EMA와 15% 이상 이격 시 경고
    }
}
# =============================================================================
# 섹션 3, 4: 상태 관리자, 웹소켓, 핵심 기능 함수
# -----------------------------------------------------------------------------
# (이전 Munin 빌드와 동일, 상세 코드 생략)
class BotState: pass; STATE = BotState(); async def command_handler(websocket, path): pass; async def start_websocket_server(): pass
async def send_discord_notification(message, color=0x00BFFF, symbol_footer=None): pass
async def fetch_data(exchange, symbol, timeframe, limit): pass
# ... (기타 모든 핵심 함수)

# =============================================================================
# 섹션 5: [완성] '엔진' 및 '프로토콜'
# -----------------------------------------------------------------------------

# --- 5.1, 5.2, 5.3: 오라클, 발키리, 무닌 엔진 ---
# (이전 Munin 빌드와 동일, 상세 코드 생략)
class Deja_Vu_Analyzer: pass
class ValkyrieFailsafe: pass
async def analyze_munin_engine(exchange, symbol, timeframe): pass

# --- 5.4 [완성] '후긴' & '서퍼' 통합 엔진 (스톰브레이커) ---
async def analyze_hugin_surfer_engine(exchange, symbol, config):
    """스톰브레이커의 '후긴(반동 저격)'과 '서퍼(단기 과열)' 분석을 실행합니다."""
    try:
        tf = config['timeframes']
        
        # 1. 후긴 엔진: 반동 저격 기회 탐색 (검성의 로직)
        decision, reason, exec_candle, df_for_chart = None, "No Signal", None, None
        
        # 거시(1h) 및 전술(15m) 분석
        df_macro = await fetch_data(exchange, symbol, tf['macro'], 201)
        if df_macro is None: return {"error": "Macro Data Error"}
        df_macro.ta.ema(length=200, append=True, col_names=('EMA_200',))
        macro_bias = "LONG" if df_macro.iloc[-1]['close'] > df_macro.iloc[-1]['EMA_200'] else "SHORT"

        df_tactic = await fetch_data(exchange, symbol, tf['tactic'], 100)
        if df_tactic is None: return {"error": "Tactic Data Error"}
        df_tactic.ta.ema(length=50, append=True, col_names=('EMA_50',))
        
        tactic_permission = False
        if macro_bias == "LONG" and df_tactic.iloc[-1]['close'] > df_tactic.iloc[-1]['EMA_50']: tactic_permission = True
        if macro_bias == "SHORT" and df_tactic.iloc[-1]['close'] < df_tactic.iloc[-1]['EMA_50']: tactic_permission = True
        
        if tactic_permission:
            df_exec = await fetch_data(exchange, symbol, tf['execution'], 100)
            if df_exec is None: return {"error": "Execution Data Error"}
            stoch_rsi = df_exec.ta.stochrsi(length=14, rsi_length=14, k=3, d=3)
            df_exec = df_exec.join(stoch_rsi)
            
            latest = df_exec.iloc[-2]; prev = df_exec.iloc[-3]
            k_latest = latest['STOCHRSIk_14_14_3_3']; d_latest = latest['STOCHRSId_14_14_3_3']
            k_prev = prev['STOCHRSIk_14_14_3_3']; d_prev = prev['STOCHRSId_14_14_3_3']

            # 이중 확인: K선이 20/80을 돌파하고, K선이 D선을 교차해야 함
            if macro_bias == "LONG" and k_prev < 20 and k_latest > 20 and k_prev < d_prev and k_latest > d_latest:
                decision, reason, exec_candle, df_for_chart = 'buy', "Pullback Sniping (L)", latest.to_dict(), df_exec.to_json()
            if macro_bias == "SHORT" and k_prev > 80 and k_latest < 80 and k_prev > d_prev and k_latest < d_latest:
                decision, reason, exec_candle, df_for_chart = 'sell', "Pullback Sniping (S)", latest.to_dict(), df_exec.to_json()

        # 2. 서퍼 엔진: 단기 추세 소진 점수 계산
        surfer_score = 0
        if config['engines']['surfer']['enabled']:
            df_surf = await fetch_data(exchange, symbol, config['engines']['surfer']['timeframe'], 100)
            if df_surf is not None:
                ema_period = config['engines']['surfer']['ema_period']
                df_surf.ta.ema(length=ema_period, append=True, col_names=(f'EMA_{ema_period}',))
                latest_surf = df_surf.iloc[-1]
                divergence = (latest_surf['close'] - latest_surf[f'EMA_{ema_period}']) / latest_surf[f'EMA_{ema_period}'] * 100
                
                # 점수화 (0~100점). 15% 이격 시 100점.
                surfer_score = min(100, (abs(divergence) / config['engines']['surfer']['score_threshold_warn']) * 100)

        return {"decision": decision, "reason": reason, "exec_candle": exec_candle,
                "df_for_chart": df_for_chart, "surfer_score": surfer_score, "error": None}
    except Exception as e:
        logging.error(f"[{symbol}] '후긴/서퍼' 엔진 오류 발생: {e}")
        return {"error": str(e)}

# =============================================================================
# 섹션 6: 메인 실행 로직 - '스톰브레이커'의 의지 (전략 분석가)
# -----------------------------------------------------------------------------
async def run_stormbreaker_analyst_strategy():
    # ... (초기화 로직은 이전과 동일) ...
    
    while True:
        try:
            # ... (발키리, 오라클, 정보 수집 로직은 이전과 동일) ...
            
            # --- D. 분석 및 결정 단계 ---
            for symbol in CONFIG['symbols']:
                if symbol not in STATE._state['positions']:
                    
                    # ⭐️ '후긴/서퍼' 엔진 호출
                    hugin_result = await analyze_hugin_surfer_engine(binance, symbol, CONFIG)
                    valkyrie_failsafe.update_heartbeat("hugin_surfer")
                    
                    # ⭐️ 분석 결과 UI 및 로그에 보고
                    hugin_reason = hugin_result.get("reason", "Error")
                    surfer_score = hugin_result.get("surfer_score", 0)
                    
                    signal_text = f"{hugin_reason} | Surfer: {surfer_score:.1f}"
                    STATE.update_state_sync({"symbols": {symbol: {"huginSignal": signal_text}}})
                    if hugin_result.get('error'):
                        STATE.add_log_sync("WARNING", f"Hugin Engine Degraded [{symbol}]: {hugin_result['error']}")

            await asyncio.sleep(CONFIG['intervals']['main_loop'])

        except Exception as e:
            STATE.add_log_sync("ERROR", f"메인 루프 오류: {e}")
            await asyncio.sleep(60)
            
    # ... (종료 로직) ...

# ... (이하 섹션 7: 프로그램 시작점)