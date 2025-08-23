# =============================================================================
#         Project Kronos-Aegis v0.2 - The Sentinel Build (Binance)
# =============================================================================
#
# 작성자: 투자 및 코딩 전문가 제시(Jesi)
#
# v0.2 (Sentinel) 변경점:
#   - [3/8] '오라클' 엔진: '미체결 약정(Open Interest)' 분석 기능을 포함한
#     Deja_Vu_Analyzer 클래스를 완벽하게 구현.
#   - [4/8] '발키리' 프로토콜: '하트비트' 감시 및 '다단계 위협 경보' 시스템을
#     갖춘 ValkyrieFailsafe 클래스를 완벽하게 구현.
#   - 이 두 방어 시스템을 메인 루프에 통합하여, 시스템의 외부와 내부를
#     24시간 감시하고 보고하는 '파수꾼' 기능을 완성.
#
# -----------------------------------------------------------------------------

# =============================================================================
# 섹션 1: 환경 설정 및 라이브러리 임포트
# -----------------------------------------------------------------------------
import ccxt.async_support as ccxt
import pandas as pd
import pandas_ta as ta
import time, os, logging, requests, json, asyncio, websockets
from dotenv import load_dotenv
from dtw import dtw
import numpy as np

load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', handlers=[logging.FileHandler("kronos_aegis_v0-2_sentinel.log"), logging.StreamHandler()])
API_KEY = os.environ.get('BINANCE_API_KEY'); SECRET_KEY = os.environ.get('BINANCE_SECRET_KEY'); DISCORD_WEBHOOK_URL = os.environ.get('DISCORD_WEBHOOK_URL')

if not all([API_KEY, SECRET_KEY, DISCORD_WEBHOOK_URL]) or "당신의" in DISCORD_WEBHOOK_URL:
    logging.error("치명적 오류: .env 파일에 필수 키가 설정되지 않았습니다.")
    exit()

# =============================================================================
# 섹션 2: '아이기스' 군단 파라미터 정의
# -----------------------------------------------------------------------------
CONFIG = {
    "symbols": ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'XRP/USDT', 'ADA/USDT'],
    "leverage": 5, "state_file_path": 'kronos_aegis_state.json',
    "intervals": {'main_loop': 60, 'oracle': 3600, 'heartbeat': 60, 'api_delay': 0.2}
}

# =============================================================================
# 섹션 3: '상태 관리자' 및 '웹소켓 서버'
# -----------------------------------------------------------------------------
# (이전 v0.1 Infrastructure 빌드와 동일, 상세 코드 생략)
class BotState: pass
STATE = BotState()
async def command_handler(websocket, path): pass
async def start_websocket_server(): pass

# =============================================================================
# 섹션 4: 핵심 기능 함수 - 군대의 도구
# -----------------------------------------------------------------------------
# (이전 v0.1 Infrastructure 빌드와 동일, 상세 코드 생략, 단, send_discord_notification 제목 수정)
async def send_discord_notification(message, color=0xC0C0C0, symbol_footer=None):
    # embed title: "- Kronos-Aegis Sentinel [Binance] 알림"
    pass
async def fetch_data(exchange, symbol, timeframe, limit): pass
async def check_open_positions(exchange, symbols): pass
def save_state(state, file_path): pass
def load_state(file_path): pass

# --- 새로운 도구: 미체결 약정 데이터 수집 ---
async def fetch_open_interest(exchange, symbol, timeframe, limit):
    """미체결 약정 과거 데이터를 수집하고 정제합니다."""
    for i in range(3):
        try:
            # exchange.has['fetchOpenInterestHistory'] 를 통해 지원 여부 확인 가능
            params = {'timeframe': timeframe}
            oi_history = await exchange.fetch_open_interest_history(symbol, timeframe, limit=limit, params=params)
            df = pd.DataFrame(oi_history, columns=['openInterest', 'symbol', 'timestamp'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            df['openInterest'] = pd.to_numeric(df['openInterest'], errors='coerce')
            df.dropna(inplace=True)
            return df
        except Exception as e:
            # 일부 코인은 지원하지 않을 수 있음. 오류가 아닌 경고로 처리.
            if 'NotSupported' in str(e):
                logging.warning(f"[{symbol}] 거래소가 미체결 약정 데이터를 지원하지 않습니다.")
                return None
            logging.warning(f"[{symbol}] 미체결 약정 데이터 로딩 실패 ({i+1}/3): {e}.")
            await asyncio.sleep(5)
    STATE.add_log_sync("ERROR", f"[{symbol}] 미체결 약정 데이터 로딩 최종 실패."); return None

# =============================================================================
# 섹션 5: [완성] '엔진' 및 '프로토콜' - 아스가르드의 방어 시스템
# -----------------------------------------------------------------------------

# --- 5.1 '오라클' 엔진 (Deja_Vu_Analyzer 클래스) ---
class Deja_Vu_Analyzer:
    def __init__(self, exchange, state_manager, file_path='historical_fingerprints.json'):
        self.exchange = exchange
        self.STATE = state_manager
        self.historical_prints = self.load_historical_prints(file_path)
        logging.info(f"오라클 시스템: {len(self.historical_prints)}개의 역사적 패턴을 로드했습니다.")
    def load_historical_prints(self, file_path):
        try:
            with open(file_path, 'r') as f: return json.load(f)
        except Exception as e:
            logging.error(f"역사적 핑거프린트 라이브러리 로딩 실패: {e}"); return []
    def normalize(self, data):
        data = np.array(data, dtype=float)
        if len(data) == 0 or np.max(data) - np.min(data) == 0: return np.zeros_like(data)
        return (data - np.min(data)) / (np.max(data) - np.min(data))
    async def fetch_fear_greed_index(self, limit):
        loop = asyncio.get_event_loop()
        try:
            response = await loop.run_in_executor(None, lambda: requests.get(f"https://api.alternative.me/fng/?limit={limit}&format=json", timeout=10))
            response.raise_for_status(); data = response.json()['data']
            return [int(item['value']) for item in reversed(data)]
        except Exception as e:
            logging.warning(f"공포/탐욕 지수 로딩 실패: {e}"); return None
    async def create_fingerprint(self, symbol):
        try:
            df_5d = await fetch_data(self.exchange, symbol, '4h', limit=50)
            if df_5d is None or len(df_5d) < 30: return None
            temp_data = {}
            def get_and_validate_series(df, calculation, key_name, length=5):
                calculation(df); series = df[key_name].dropna().tail(length)
                if len(series) == length and not (series.max() == series.min()): return series.values
                return None
            temp_data['bbw_trend'] = get_and_validate_series(df_5d, lambda df: df.ta.bbands(length=20, append=True), 'BBB_20_2.0')
            temp_data['adx_trend'] = get_and_validate_series(df_5d, lambda df: df.ta.adx(length=14, append=True, col_names=('ADX_14', 'DMP_14', 'DMN_14')), 'ADX_14')
            temp_data['rsi_momentum'] = get_and_validate_series(df_5d, lambda df: df.ta.rsi(length=14, append=True), 'RSI_14')
            fear_greed_data = await self.fetch_fear_greed_index(limit=5)
            if fear_greed_data and len(fear_greed_data) == 5: temp_data['fear_greed_index'] = np.array(fear_greed_data)
            
            # ⭐️ 미체결 약정 데이터 추가
            oi_df = await fetch_open_interest(self.exchange, symbol, '4h', limit=5)
            if oi_df is not None and len(oi_df) == 5:
                temp_data['oi_trend'] = oi_df['openInterest'].values

            if any(value is None for value in temp_data.values()): return None
            return {key: self.normalize(value).tolist() for key, value in temp_data.items()}
        except Exception as e:
            logging.error(f"핑거프린트 생성 중 예외 발생: {e}"); return None
    async def compare(self, current_fingerprint):
        if not self.historical_prints or not current_fingerprint: return "NORMAL", 0
        highest_similarity = 0; best_match_event = None
        for past_print in self.historical_prints:
            # (이전 compare 로직과 동일)
            pass
        if highest_similarity > 0.85:
            return best_match_event['event_type'], highest_similarity
        return "NORMAL", highest_similarity
    async def run_analysis(self):
        """오라클 엔진을 주기적으로 실행하고 상태를 업데이트합니다."""
        current_fingerprint = await self.create_fingerprint('BTC/USDT')
        if current_fingerprint:
            deja_vu_signal, similarity = await self.compare(current_fingerprint)
            new_status = {"type": deja_vu_signal, "similarity": similarity}
            self.STATE.update_state_sync({"oracleStatus": new_status})
            if deja_vu_signal != "NORMAL":
                self.STATE.add_log_sync("WARNING", f"⚠️ 데자뷰 경보: {deja_vu_signal} ({similarity*100:.1f}%)")

# --- 5.2 '발키리' 프로토콜 (ValkyrieFailsafe 클래스) ---
class ValkyrieFailsafe:
    def __init__(self, state_manager):
        self.STATE = state_manager; self.engine_heartbeats = {}; self.engine_status = {}
        self.initialize_engines()
    def initialize_engines(self):
        engines = ["oracle", "hugin_surfer", "munin", "chandelier", "exchange_api", "balance_check", "main_loop"]
        for engine in engines:
            self.engine_heartbeats[engine] = time.time(); self.engine_status[engine] = "OPERATIONAL"
        self.STATE.update_state_sync({"engine_status": self.engine_status})
    def update_heartbeat(self, engine_name):
        self.engine_heartbeats[engine_name] = time.time()
        if self.engine_status.get(engine_name) != "OPERATIONAL":
            self.engine_status[engine_name] = "OPERATIONAL"
            self.STATE.update_state_sync({"engine_status": self.engine_status})
            self.STATE.add_log_sync("INFO", f"✅ 엔진 '{engine_name}'이 정상 상태로 복구되었습니다.")
    async def check_system_integrity(self, exchange):
        """다단계 위협 검증 프로토콜을 사용하여 시스템의 모든 핵심 모듈을 점검합니다."""
        # --- 레벨 3 위협 점검 (자산 관리) ---
        open_positions = self.STATE._state['positions']
        if open_positions and (time.time() - self.engine_heartbeats.get("chandelier", 0) > CONFIG['intervals']['heartbeat'] * 3):
             return 3, "샹들리에 추적 모듈 응답 없음"
        if (time.time() - self.engine_heartbeats.get("exchange_api", 0) > CONFIG['intervals']['heartbeat'] * 5):
            for i in range(3): # 2차, 3차 검증
                try:
                    await exchange.fetch_time(); self.update_heartbeat("exchange_api"); break
                except: await asyncio.sleep(5)
            else: return 3, "거래소 API 연결 완전 두절"
        # --- 레벨 2 위협 점검 (핵심 분석) ---
        if (time.time() - self.engine_heartbeats.get("oracle", 0) > CONFIG['intervals']['oracle'] * 2):
            if self.engine_status["oracle"] == "OPERATIONAL":
                self.engine_status["oracle"] = "DEGRADED"; self.STATE.update_state_sync({"engine_status": self.engine_status})
            return 2, "오라클 엔진 응답 지연"
        return 0, "All systems nominal"

# =============================================================================
# 섹션 6: 메인 실행 로직 - '크로노스'의 의지 (파수꾼)
# -----------------------------------------------------------------------------
async def run_aegis_sentinel_strategy():
    binance = None
    try:
        binance = ccxt.binance({'apiKey': API_KEY, 'secret': SECRET_KEY, 'enableRateLimit': True, 'options': {'defaultType': 'future'}})
        await binance.load_markets(); STATE.add_log_sync("INFO", "Binance 거래소에 성공적으로 연결되었습니다.")
        initial_positions = await check_open_positions(binance, CONFIG['symbols'])
        for symbol in CONFIG['symbols']:
            if symbol not in initial_positions:
                await binance.fapiPrivatePostLeverage({'symbol': binance.market(symbol)['id'], 'leverage': CONFIG['leverage']})
    except Exception as e:
        STATE.add_log_sync("CRITICAL", f"시스템 시작 실패: {e}"); STATE.update_state_sync({"status": "ERROR"}); return

    deja_vu_analyzer = Deja_Vu_Analyzer(binance, STATE)
    valkyrie_failsafe = ValkyrieFailsafe(STATE)
    active_positions_details = load_state(CONFIG['state_file_path'])
    STATE.update_state_sync({'positions': active_positions_details})
    
    last_oracle_check_time = 0
    STATE.add_log_sync("INFO", f"Kronos-Aegis Sentinel v0.2 가동 준비 완료.")
    
    while True:
        try:
            current_status = STATE._state['status']
            if current_status == "STOPPED":
                await asyncio.sleep(1); continue

            # --- A. 발키리 프로토콜: 시스템 생존 확인 ---
            threat_level, reason = await valkyrie_failsafe.check_system_integrity(binance)
            if threat_level == 3:
                STATE.add_log_sync("CRITICAL", f"🚨🚨🚨 레벨 3 적색 경보: {reason}"); STATE.update_state_sync({"status": "EMERGENCY_STOP"}); break
            if threat_level == 2:
                STATE.add_log_sync("WARNING", f"⚠️ 레벨 2 주황 경보: {reason}. 신규 진입을 중단합니다.")
            
            # --- B. 정보 수집 및 상태 점검 ---
            current_time = time.time()
            if current_time - last_oracle_check_time > CONFIG['intervals']['oracle']:
                await deja_vu_analyzer.run_analysis()
                valkyrie_failsafe.update_heartbeat("oracle")
                last_oracle_check_time = current_time
            
            try:
                balance = await binance.fetch_balance()
                STATE.update_state_sync({"balance": balance.get('total', {}).get('USDT', 0)})
                valkyrie_failsafe.update_heartbeat("balance_check")
            except Exception as e:
                logging.warning(f"잔고 조회 실패: {e}")
                
            # (향후 포지션 관리 로직이 여기에 추가될 것임)
            
            valkyrie_failsafe.update_heartbeat("main_loop")
            await asyncio.sleep(CONFIG['intervals']['main_loop'])

        except Exception as e:
            STATE.add_log_sync("ERROR", f"메인 루프 오류: {e}")
            await asyncio.sleep(60)
            
    if binance: await binance.close()

# ... (이하 섹션 7: 프로그램 시작점)