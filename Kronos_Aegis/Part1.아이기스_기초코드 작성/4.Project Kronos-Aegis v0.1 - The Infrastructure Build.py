# =============================================================================
#         Project Kronos-Aegis v0.1 - The Infrastructure Build
# =============================================================================
#
# 작성자: 투자 및 코딩 전문가 제시(Jesi)
#
# v0.1 (Infrastructure) 변경점:
#   - [1/8] '발할라의 심장': UI와의 실시간 양방향 통신을 위한 'BotState'
#     상태 관리자 및 'Websocket Server' 완벽 구현.
#   - [2/8] '군대의 도구': 데이터 수집, 포지션 확인, 상태 저장/복원 등
#     모든 엔진이 공통으로 사용할 핵심 기능 라이브러리 제작 완료.
#   - 모든 코드는 '비동기(asyncio)' 환경에 최적화되었으며, 과거의 모든
#     오류(데이터 타입, API 비호환성 등)를 방지하는 설계를 적용.
#
# -----------------------------------------------------------------------------

# =============================================================================
# 섹션 1: 환경 설정 및 라이브러리 임포트
# -----------------------------------------------------------------------------
import ccxt.async_support as ccxt
import pandas as pd
import time
import os
import logging
import requests
import json
from dotenv import load_dotenv
import numpy as np
import asyncio
import websockets

# --- .env 파일 로드 및 기본 설정 ---
load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', handlers=[logging.FileHandler("kronos_aegis_v0-1_infra.log"), logging.StreamHandler()])
API_KEY = os.environ.get('BINANCE_API_KEY'); SECRET_KEY = os.environ.get('BINANCE_SECRET_KEY'); DISCORD_WEBHOOK_URL = os.environ.get('DISCORD_WEBHOOK_URL')

if not all([API_KEY, SECRET_KEY, DISCORD_WEBHOOK_URL]) or "당신의" in DISCORD_WEBHOOK_URL:
    logging.error("치명적 오류: .env 파일에 필수 키가 설정되지 않았습니다.")
    exit()

# =============================================================================
# 섹션 2: '아이기스' 군단 파라미터 정의 (설정 파일)
# -----------------------------------------------------------------------------
CONFIG = {
    "symbols": ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'XRP/USDT', 'ADA/USDT'],
    "leverage": 5, "state_file_path": 'kronos_aegis_state.json',
    "intervals": {'main_loop': 60, 'api_delay': 0.2} # 메인 루프 60초, API 요청 0.2초 딜레이
}

# =============================================================================
# 섹션 3: [1/8] '발할라의 심장' - 상태 관리자 및 웹소켓 서버
# -----------------------------------------------------------------------------
class BotState:
    """봇의 모든 상태를 중앙에서 관리하고, 변경 시 UI 클라이언트에 알리는 클래스."""
    def __init__(self):
        self._state = {
            "status": "STOPPED", "balance": 10000, "oracleStatus": {"type": "NORMAL", "similarity": 0},
            "symbols": {s: {"symbol": s} for s in CONFIG['symbols']},
            "positions": {}, "logs": [], "config": CONFIG, "engine_status": {}
        }
        self.clients = set()
        # ⭐️ 메인 스레드에서 실행되는 비동기 루프를 저장
        try:
            self.loop = asyncio.get_running_loop()
        except RuntimeError:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            
        self.add_log_sync("INFO", "Kronos-Aegis Infrastructure Initialized. Bot is stopped.")

    def get_state_for_ui(self):
        state_copy = self._state.copy()
        state_copy['positions'] = list(self._state['positions'].values())
        return state_copy

    def update_state_sync(self, new_data):
        if 'symbols' in new_data:
            for symbol, data in new_data['symbols'].items():
                if symbol in self._state['symbols']: self._state['symbols'][symbol].update(data)
                else: self._state['symbols'][symbol] = data
            del new_data['symbols']
        self._state.update(new_data)
        # ⭐️ 다른 스레드에서 안전하게 비동기 함수를 호출
        if self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self.broadcast(), self.loop)

    def add_log_sync(self, level, message):
        log_entry = {'timestamp': pd.Timestamp.now().isoformat(), 'level': level, 'message': message}
        self._state['logs'] = (self._state['logs'] + [log_entry])[-100:]
        if self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self.broadcast(), self.loop)

    async def broadcast(self):
        if self.clients:
            message = json.dumps(self.get_state_for_ui(), default=str)
            # gather를 통해 모든 클라이언트에 동시에 전송
            await asyncio.gather(*[client.send(message) for client in self.clients], return_exceptions=True)

    async def register(self, websocket):
        self.clients.add(websocket); logging.info(f"UI 클라이언트 연결됨: {websocket.remote_address}")
        await websocket.send(json.dumps(self.get_state_for_ui(), default=str))

    async def unregister(self, websocket):
        self.clients.remove(websocket); logging.info(f"UI 클라이언트 연결 끊김: {websocket.remote_address}")

STATE = BotState()

async def command_handler(websocket, path):
    """UI로부터 명령을 수신하고 처리하는 핸들러."""
    await STATE.register(websocket)
    try:
        async for message in websocket:
            try:
                command = json.loads(message)
                logging.info(f"UI로부터 명령 수신: {command}")
                action = command.get('action')
                if action == 'TOGGLE_BOT':
                    current_status = STATE._state['status']
                    new_status = "RUNNING" if current_status == "STOPPED" else "STOPPED"
                    STATE.update_state_sync({"status": new_status})
                    STATE.add_log_sync("INFO", f"Bot status changed to {new_status} by UI command.")
                elif action == 'UPDATE_CONFIG':
                    new_config = command.get('payload', {})
                    # ⭐️ UI에서 받은 설정으로 CONFIG 업데이트. 
                    # 더 안전한 설계를 위해, 변경 가능한 키를 제한하는 것이 좋음.
                    CONFIG.update(new_config)
                    STATE.update_state_sync({"config": CONFIG})
                    STATE.add_log_sync("INFO", "Configuration updated by UI command.")
            except Exception as e:
                logging.error(f"명령 처리 중 오류: {e}")
    finally:
        await STATE.unregister(websocket)

async def start_websocket_server():
    """웹소켓 서버를 실행하는 최상위 함수."""
    async with websockets.serve(command_handler, "localhost", 8765):
        STATE.add_log_sync("INFO", "발할라 통신 시스템(Websocket)이 8765 포트에서 가동을 시작합니다.")
        await asyncio.Future()  # 영원히 실행

# =============================================================================
# 섹션 4: [2/8] '군대의 도구' - 핵심 기능 라이브러리
# -----------------------------------------------------------------------------
async def send_discord_notification(message, color=0xC0C0C0, symbol_footer=None):
    """디스코드로 메시지를 전송합니다."""
    loop = asyncio.get_event_loop()
    try:
        embed = {"title": "⚙️ Kronos-Aegis [Binance] 알림", "description": message, "color": color, "footer": {"text": f"by Jesi (Aegis Infrastructure v0.1)"}}
        if symbol_footer: embed["footer"]["text"] = f"{symbol_footer} | {embed['footer']['text']}"
        payload = {"embeds": [embed]}
        # requests는 비동기 라이브러리가 아니므로, run_in_executor를 사용
        await loop.run_in_executor(None, lambda: requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=10))
    except Exception as e:
        logging.error(f"디스코드 알림 전송 실패: {e}")

async def fetch_data(exchange, symbol, timeframe, limit):
    """
    안정적인 데이터 로딩 및 '데이터 정제소' 프로토콜이 포함된 함수.
    """
    for i in range(3):
        try:
            ohlcv = await exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms'); df.set_index('timestamp', inplace=True)
            
            # --- 데이터 정제소 프로토콜 ---
            numeric_cols = ['open', 'high', 'low', 'close', 'volume']
            df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors='coerce')
            df.dropna(inplace=True) # 결측치(NaN)가 있는 행 제거
            df = df.astype(np.float64) # 모든 숫자 타입을 np.float64로 통일
            if df.empty or (df['volume'] == 0).any():
                logging.warning(f"[{symbol}] 데이터 품질 검사 실패. 재시도합니다... ({i+1}/3)")
                await asyncio.sleep(5); continue
            return df
        except Exception as e:
            logging.warning(f"[{symbol}] {timeframe} 데이터 로딩 실패 ({i+1}/3): {e}.")
            await asyncio.sleep(5)
    STATE.add_log_sync("ERROR", f"[{symbol}] {timeframe} 데이터 로딩 최종 실패."); return None

async def check_open_positions(exchange, symbols):
    """여러 심볼의 포지션 정보를 한번에 가져옵니다. (안전 조회 방식 적용)"""
    try:
        positions = await exchange.fetch_positions(symbols)
        # ⭐️ .get()을 사용하여 안전하게 데이터 조회
        return {p.get('symbol'): p for p in positions if float(p.get('contracts', 0)) != 0}
    except Exception as e:
        logging.error(f"포지션 정보 확인 중 오류 발생: {e}"); return {}

def save_state(state, file_path):
    """'블랙박스' 시스템: 시스템의 현재 상태를 JSON 파일에 저장합니다."""
    try:
        with open(file_path, 'w') as f:
            serializable_state = {}
            for symbol, data in state.items():
                serializable_data = data.copy()
                if 'entry_time' in serializable_data and isinstance(serializable_data['entry_time'], pd.Timestamp):
                    serializable_data['entry_time'] = serializable_data['entry_time'].isoformat()
                serializable_state[symbol] = serializable_data
            json.dump(serializable_state, f, indent=4)
    except Exception as e:
        logging.error(f"상태 저장 실패: {e}")

def load_state(file_path):
    """'블랙박스' 시스템: JSON 파일에서 시스템의 상태를 복원합니다."""
    if os.path.exists(file_path):
        try:
            with open(file_path, 'r') as f:
                loaded_state = json.load(f)
                for symbol, data in loaded_state.items():
                    if 'entry_time' in data:
                        data['entry_time'] = pd.to_datetime(data['entry_time'])
                return loaded_state
        except Exception as e:
            logging.error(f"상태 복원 실패: {e}")
    return {}

# =============================================================================
# 섹션 5: 메인 실행 로직 - '크로노스'의 의지 (기반 시설 테스트)
# -----------------------------------------------------------------------------
async def run_aegis_infrastructure_test():
    """'크로노스-아이기스'의 기반 시설을 테스트하고 감시하는 메인 로직입니다."""
    binance = None
    try:
        binance = ccxt.binance({'apiKey': API_KEY, 'secret': SECRET_KEY, 'enableRateLimit': True, 'options': {'defaultType': 'future'}})
        await binance.load_markets()
        STATE.add_log_sync("INFO", "Binance 거래소에 성공적으로 연결되었습니다.")
        
        # --- 사전 비행 점검 ---
        initial_positions = await check_open_positions(binance, CONFIG['symbols'])
        for symbol in CONFIG['symbols']:
            if symbol not in initial_positions:
                await binance.fapiPrivatePostLeverage({'symbol': binance.market(symbol)['id'], 'leverage': CONFIG['leverage']})
        STATE.add_log_sync("INFO", "사전 비행 점검 및 레버리지 설정 완료.")

    except Exception as e:
        STATE.add_log_sync("CRITICAL", f"시스템 시작 실패: {e}"); STATE.update_state_sync({"status": "ERROR"}); return

    # --- 상태 복원 ---
    active_positions_details = load_state(CONFIG['state_file_path'])
    STATE.update_state_sync({'positions': active_positions_details})
    STATE.add_log_sync("INFO", f"{len(active_positions_details)}개의 포지션 상태를 블랙박스에서 복원했습니다.")
    
    # --- 무한 루프 시작 ---
    while True:
        try:
            current_status = STATE._state['status']
            if current_status == "STOPPED":
                await asyncio.sleep(1); continue
            
            # --- 상태 점검 및 보고 ---
            balance = await binance.fetch_balance()
            real_open_positions = await check_open_positions(binance, CONFIG['symbols'])
            
            # (향후 여기에 '실종자 수색대' 동기화 로직 추가)

            STATE.update_state_sync({
                "balance": balance.get('total', {}).get('USDT', 0),
                "positions": real_open_positions
            })
            STATE.add_log_sync("INFO", f"시스템 상태 점검 완료. 현재 자산: ${STATE._state['balance']:.2f}")

            await asyncio.sleep(CONFIG['intervals']['main_loop'])

        except Exception as e:
            STATE.add_log_sync("ERROR", f"메인 루프 오류: {e}")
            await asyncio.sleep(60)
            
    if binance: await binance.close()

# =============================================================================
# 섹션 7: 프로그램 시작점 - 신화의 시작
# -----------------------------------------------------------------------------
async def main():
    """웹소켓 서버와 트레이딩 봇을 동시에 비동기적으로 실행합니다."""
    server_task = asyncio.create_task(start_websocket_server())
    trading_task = asyncio.create_task(run_aegis_infrastructure_test())
    await asyncio.gather(server_task, trading_task)

if __name__ == "__main__":
    try:
        logging.info(" === Project Kronos-Aegis v0.1 - Infrastructure Build Initializing... === ")
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info(" === System Shutdown Initiated by User === ")